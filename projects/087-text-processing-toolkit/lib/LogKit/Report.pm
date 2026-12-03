package LogKit::Report;

# LogKit::Report -- aggregate parsed records into summary statistics and
# render them as plain text, Markdown or JSON.
#
# Aggregation is a single pass over the records using hashes as counters,
# which is the idiomatic Perl way to build frequency tables.

use strict;
use warnings;
use Exporter 'import';
use JSON::PP ();
use POSIX qw(strftime);
use List::Util qw(sum0 max);

our @EXPORT_OK = qw(summarize top_n message_signature render_text render_markdown render_json filter_records);

# top_n(\%counts, $n) -> list of [key, count], highest count first,
# ties broken alphabetically so output is deterministic.
sub top_n {
    my ($counts, $n) = @_;
    my @keys = sort { $counts->{$b} <=> $counts->{$a} or $a cmp $b } keys %$counts;
    splice @keys, $n if defined $n && @keys > $n;
    return map { [ $_, $counts->{$_} ] } @keys;
}

# filter_records(\@records, %opts) -> \@filtered
#   match   => regex applied to the raw line
#   exclude => regex; lines matching are dropped
#   level   => minimum level (INFO < WARN < ERROR < FATAL)
#   field   => { name => regex } per-field filters
sub filter_records {
    my ($records, %opt) = @_;
    my %rank = (TRACE => 0, DEBUG => 1, INFO => 2, WARN => 3, ERROR => 4, FATAL => 5);
    my $match   = defined $opt{match}   ? qr/$opt{match}/   : undef;
    my $exclude = defined $opt{exclude} ? qr/$opt{exclude}/ : undef;
    my $min     = defined $opt{level} ? $rank{ uc $opt{level} } : undef;
    die "Unknown level '$opt{level}'\n" if defined $opt{level} && !defined $min;
    my %field = map { $_ => qr/$opt{field}{$_}/ } keys %{ $opt{field} || {} };

    my @out = grep {
        my $r = $_;
        (!$match   || $r->{raw} =~ $match)
        && (!$exclude || $r->{raw} !~ $exclude)
        && (!defined $min || ($rank{ $r->{level} // 'INFO' } // 2) >= $min)
        && !grep { my $v = $r->{$_} // $r->{kv}{$_}; !defined $v || $v !~ $field{$_} } keys %field
    } @$records;
    return \@out;
}

# message_signature($text) -> $text with variable parts replaced by tokens.
# Order matters: IPs before plain numbers, or "10.0.0.5" becomes "<N>.<N>...".
sub message_signature {
    my ($sig) = @_;
    $sig //= '';
    $sig =~ s/\b\d{1,3}(?:\.\d{1,3}){3}\b/<IP>/g;
    $sig =~ s/\b0x[0-9a-f]+\b/<HEX>/gi;
    $sig =~ s/(?<=[=\s])"[^"]*"/<STR>/g;
    $sig =~ s/\b\d+(?:\.\d+)?\b/<N>/g;
    return $sig;
}

# summarize(\@records, top => N) -> hashref of statistics
sub summarize {
    my ($records, %opt) = @_;
    my $top = $opt{top} // 5;
    my (%by_format, %by_level, %by_status_class, %by_ip, %by_path,
        %by_hour, %by_program, %by_message, %bytes_by_path);
    my ($bytes, $min_t, $max_t) = (0, undef, undef);

    for my $r (@$records) {
        $by_format{ $r->{format} }++;
        $by_level{ $r->{level} // 'INFO' }++;

        if (defined(my $t = $r->{epoch})) {
            $min_t = $t if !defined $min_t || $t < $min_t;
            $max_t = $t if !defined $max_t || $t > $max_t;
            $by_hour{ strftime('%Y-%m-%d %H:00', gmtime $t) }++;
        }

        if ($r->{format} eq 'combined') {
            $by_status_class{ substr($r->{status}, 0, 1) . 'xx' }++;
            $by_ip{ $r->{ip} }++;
            $by_path{ $r->{path_only} }++;
            $bytes += $r->{bytes};
            $bytes_by_path{ $r->{path_only} } += $r->{bytes};
        }
        else {
            $by_program{ $r->{program} // $r->{component} // '-' }++;
            # Collapse numbers/hex/IPs so similar messages group together:
            # "user 42 failed" and "user 7 failed" become "user <N> failed".
            $by_message{ message_signature($r->{message}) }++;
        }
    }

    my $total = @$records;
    my $errors = ($by_level{ERROR} // 0) + ($by_level{FATAL} // 0);
    return {
        total        => $total,
        errors       => $errors,
        error_rate   => $total ? sprintf('%.2f', 100 * $errors / $total) + 0 : 0,
        first_seen   => defined $min_t ? strftime('%Y-%m-%dT%H:%M:%SZ', gmtime $min_t) : undef,
        last_seen    => defined $max_t ? strftime('%Y-%m-%dT%H:%M:%SZ', gmtime $max_t) : undef,
        formats      => \%by_format,
        levels       => \%by_level,
        status       => \%by_status_class,
        bytes        => $bytes,
        top_ips      => [ top_n(\%by_ip, $top) ],
        top_paths    => [ top_n(\%by_path, $top) ],
        top_bytes    => [ top_n(\%bytes_by_path, $top) ],
        top_programs => [ top_n(\%by_program, $top) ],
        top_messages => [ top_n(\%by_message, $top) ],
        per_hour     => [ map { [ $_, $by_hour{$_} ] } sort keys %by_hour ],
    };
}

# Human-friendly byte formatting: 1536 -> "1.5 KB".
sub _human_bytes {
    my ($n) = @_;
    my @u = qw(B KB MB GB TB);
    my $i = 0;
    while ($n >= 1024 && $i < $#u) { $n /= 1024; $i++ }
    return $i ? sprintf('%.1f %s', $n, $u[$i]) : "$n B";
}

# Simple ASCII bar for histograms.
sub _bar {
    my ($v, $max, $width) = @_;
    return '' unless $max;
    return '#' x (int($v / $max * $width + 0.5) || 1);
}

sub _kv_line {
    my ($h) = @_;
    return join ', ', map { "$_=$h->{$_}" } sort keys %$h;
}

sub render_text {
    my ($s) = @_;
    my @o;
    push @o, '=' x 60, 'LOG REPORT', '=' x 60;
    push @o, sprintf('%-14s %d', 'Records:', $s->{total});
    push @o, sprintf('%-14s %d (%.2f%%)', 'Errors:', $s->{errors}, $s->{error_rate});
    push @o, sprintf('%-14s %s .. %s', 'Time range:', $s->{first_seen}, $s->{last_seen})
        if $s->{first_seen};
    push @o, sprintf('%-14s %s', 'Formats:', _kv_line($s->{formats}));
    push @o, sprintf('%-14s %s', 'Levels:',  _kv_line($s->{levels}));

    if (%{ $s->{status} }) {
        push @o, sprintf('%-14s %s', 'HTTP status:', _kv_line($s->{status}));
        push @o, sprintf('%-14s %s', 'Bytes sent:', _human_bytes($s->{bytes}));
    }

    my @sections = (
        [ 'Top client IPs',      'top_ips' ],
        [ 'Top paths',           'top_paths' ],
        [ 'Most bytes by path',  'top_bytes' ],
        [ 'Top programs',        'top_programs' ],
        [ 'Top message shapes',  'top_messages' ],
    );
    for my $sec (@sections) {
        my ($title, $key) = @$sec;
        my $rows = $s->{$key};
        next unless @$rows;
        push @o, '', "$title:";
        my $w = max map { length $_->[1] } @$rows;
        push @o, sprintf("  %${w}s  %s", $_->[1], $_->[0]) for @$rows;
    }

    if (my @h = @{ $s->{per_hour} }) {
        my $max = max map { $_->[1] } @h;
        push @o, '', 'Requests per hour (UTC):';
        push @o, sprintf('  %s  %4d %s', $_->[0], $_->[1], _bar($_->[1], $max, 30)) for @h;
    }
    return join("\n", @o) . "\n";
}

sub render_markdown {
    my ($s) = @_;
    my @o = ('# Log Report', '',
        '| Metric | Value |', '|---|---|',
        "| Records | $s->{total} |",
        "| Errors | $s->{errors} ($s->{error_rate}%) |");
    push @o, "| Time range | $s->{first_seen} – $s->{last_seen} |" if $s->{first_seen};
    push @o, '| Bytes sent | ' . _human_bytes($s->{bytes}) . ' |' if %{ $s->{status} };
    for my $sec (['Top client IPs', 'top_ips'], ['Top paths', 'top_paths'],
                 ['Top programs', 'top_programs'], ['Top message shapes', 'top_messages']) {
        my $rows = $s->{ $sec->[1] };
        next unless @$rows;
        push @o, '', "## $sec->[0]", '', '| Count | Value |', '|---:|---|';
        for (@$rows) {
            (my $v = $_->[0]) =~ s/\|/\\|/g;      # escape pipes for Markdown tables
            push @o, "| $_->[1] | `$v` |";
        }
    }
    return join("\n", @o) . "\n";
}

sub render_json {
    my ($s) = @_;
    return JSON::PP->new->canonical->pretty->encode($s);
}

1;
