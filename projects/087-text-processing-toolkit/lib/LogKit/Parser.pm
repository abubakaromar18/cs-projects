package LogKit::Parser;

# LogKit::Parser -- turn raw log lines into hashrefs using named-capture regexes.
#
# Each supported format is described by a single compiled regex with named
# captures (%+). Adding a new format means adding one entry to %FORMATS plus,
# optionally, a post-processing hook that normalises fields (e.g. timestamps).

use strict;
use warnings;
use Exporter 'import';
use Time::Local qw(timegm);

our @EXPORT_OK = qw(parse_line detect_format parse_lines known_formats);

my %MONTH = (
    Jan => 0, Feb => 1, Mar => 2, Apr => 3, May  => 4,  Jun => 5,
    Jul => 6, Aug => 7, Sep => 8, Oct => 9, Nov => 10, Dec => 11,
);

# --- Format definitions -----------------------------------------------------
#
# /x lets us document each piece of the pattern inline. Named captures make
# the resulting hash self-describing, so the rest of the toolkit never has to
# know capture positions.

my %FORMATS = (
    # Apache/Nginx "combined" access log:
    # 127.0.0.1 - frank [10/Oct/2000:13:55:36 -0700] "GET /a.gif HTTP/1.0" 200 2326 "ref" "ua"
    combined => qr{
        ^
        (?<ip>\S+) \s+ (?<ident>\S+) \s+ (?<user>\S+) \s+
        \[ (?<time>[^\]]+) \] \s+
        " (?<method>[A-Z]+) \s+ (?<path>\S+) (?: \s+ (?<protocol>[^"]+) )? " \s+
        (?<status>\d{3}) \s+ (?<bytes>\d+|-)
        (?: \s+ " (?<referer>[^"]*) " \s+ " (?<agent>[^"]*) " )?
        \s* $
    }x,

    # Classic BSD syslog:
    # Mar  3 14:02:11 web01 sshd[1234]: Failed password for root from 10.0.0.5 port 22
    syslog => qr{
        ^
        (?<time> [A-Z][a-z]{2} \s+ \d{1,2} \s \d{2}:\d{2}:\d{2} ) \s+
        (?<host>\S+) \s+
        (?<program>[\w./-]+) (?: \[ (?<pid>\d+) \] )? : \s*
        (?<message>.*)
        $
    }x,

    # Application log with ISO-8601 timestamp, level and free text:
    # 2026-03-03T14:02:11Z ERROR [billing] charge failed user=42 amount=9.99
    app => qr{
        ^
        (?<time> \d{4}-\d{2}-\d{2} [T\s] \d{2}:\d{2}:\d{2} (?:\.\d+)? (?:Z|[+-]\d{2}:?\d{2})? ) \s+
        (?<level> TRACE|DEBUG|INFO|WARN(?:ING)?|ERROR|FATAL|CRITICAL ) \s+
        (?: \[ (?<component>[^\]]+) \] \s+ )?
        (?<message>.*)
        $
    }xi,
);

# Order matters for auto-detection: most specific first.
my @DETECT_ORDER = qw(combined app syslog);

sub known_formats { return @DETECT_ORDER }

# Pull key=value pairs out of free text (values may be "quoted strings").
sub _extract_kv {
    my ($text) = @_;
    my %kv;
    while ($text =~ m{ (?<k>[A-Za-z_][\w.-]*) = (?: "(?<v>[^"]*)" | (?<v>\S+) ) }gx) {
        $kv{ $+{k} } = $+{v};
    }
    return \%kv;
}

# Normalise "10/Oct/2000:13:55:36 -0700" to epoch seconds (UTC).
sub _clf_epoch {
    my ($t) = @_;
    my ($d, $mon, $y, $H, $M, $S, $sign, $oh, $om) =
        $t =~ m{^(\d{2})/(\w{3})/(\d{4}):(\d{2}):(\d{2}):(\d{2})\s+([+-])(\d{2})(\d{2})$}
        or return undef;
    return undef unless exists $MONTH{$mon};
    my $epoch  = timegm($S, $M, $H, $d, $MONTH{$mon}, $y);
    my $offset = ($oh * 3600 + $om * 60) * ($sign eq '+' ? 1 : -1);
    return $epoch - $offset;
}

# Normalise ISO-8601 to epoch seconds (UTC); missing zone is treated as UTC.
sub _iso_epoch {
    my ($t) = @_;
    my ($y, $mo, $d, $H, $M, $S, $zone) =
        $t =~ m{^(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2}):(\d{2})(?:\.\d+)?(Z|[+-]\d{2}:?\d{2})?$}
        or return undef;
    my $epoch = timegm($S, $M, $H, $d, $mo - 1, $y);
    if (defined $zone && $zone ne 'Z') {
        my ($sign, $oh, $om) = $zone =~ /^([+-])(\d{2}):?(\d{2})$/;
        $epoch -= ($oh * 3600 + $om * 60) * ($sign eq '+' ? 1 : -1);
    }
    return $epoch;
}

# Per-format post-processing: type coercion and derived fields.
my %POST = (
    combined => sub {
        my ($r) = @_;
        $r->{bytes}  = $r->{bytes} eq '-' ? 0 : 0 + $r->{bytes};
        $r->{status} = 0 + $r->{status};
        $r->{epoch}  = _clf_epoch($r->{time});
        ($r->{path_only} = $r->{path}) =~ s/\?.*\z//;   # strip query string
        $r->{level} = $r->{status} >= 500 ? 'ERROR'
                    : $r->{status} >= 400 ? 'WARN'
                    :                       'INFO';
    },
    syslog => sub {
        my ($r) = @_;
        $r->{kv} = _extract_kv($r->{message});
        # Syslog has no level field; infer one from common wording.
        $r->{level} = $r->{message} =~ /\b(?:fail(?:ed|ure)?|error|denied|invalid)\b/i
                    ? 'WARN' : 'INFO';
    },
    app => sub {
        my ($r) = @_;
        $r->{level} = uc $r->{level};
        $r->{level} = 'WARN'  if $r->{level} eq 'WARNING';
        $r->{level} = 'ERROR' if $r->{level} eq 'CRITICAL';
        $r->{epoch} = _iso_epoch($r->{time});
        $r->{kv}    = _extract_kv($r->{message});
    },
);

# detect_format($line) -> format name or undef
sub detect_format {
    my ($line) = @_;
    for my $name (@DETECT_ORDER) {
        return $name if $line =~ $FORMATS{$name};
    }
    return undef;
}

# parse_line($line, $format) -> hashref or undef
# $format may be 'auto' (the default) or any name from known_formats().
sub parse_line {
    my ($line, $format) = @_;
    $format //= 'auto';
    chomp $line;
    return undef if $line =~ /^\s*(?:#|$)/;    # skip comments and blanks

    my @try = $format eq 'auto' ? @DETECT_ORDER : ($format);
    for my $name (@try) {
        my $re = $FORMATS{$name} or die "Unknown format '$name'\n";
        next unless $line =~ $re;
        my %rec = %+;                            # copy named captures
        $rec{format} = $name;
        $rec{raw}    = $line;
        $POST{$name}->(\%rec) if $POST{$name};
        return \%rec;
    }
    return undef;
}

# parse_lines($fh_or_arrayref, $format) -> (\@records, $unparsed_count)
sub parse_lines {
    my ($src, $format) = @_;
    my (@records, $bad);
    $bad = 0;
    my $next = ref $src eq 'ARRAY'
        ? do { my $i = 0; sub { $i < @$src ? $src->[$i++] : undef } }
        : sub { scalar readline $src };
    while (defined(my $line = $next->())) {
        next if $line =~ /^\s*(?:#|$)/;
        my $rec = parse_line($line, $format);
        if ($rec) { push @records, $rec } else { $bad++ }
    }
    return (\@records, $bad);
}

1;
