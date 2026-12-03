use strict;
use warnings;
use Test::More;
use FindBin;
use lib "$FindBin::Bin/../lib";
use LogKit::Parser qw(parse_line detect_format parse_lines known_formats);

is_deeply [ known_formats() ], [qw(combined app syslog)], 'detection order';

# --- combined ---------------------------------------------------------------
my $line = '127.0.0.1 - frank [10/Oct/2000:13:55:36 -0700] "GET /a.gif?x=1 HTTP/1.0" 200 2326 "http://ex/" "Mozilla/4.08"';
is detect_format($line), 'combined', 'detects combined';
my $r = parse_line($line);
is $r->{ip},        '127.0.0.1', 'ip';
is $r->{user},      'frank',     'user';
is $r->{method},    'GET',       'method';
is $r->{path},      '/a.gif?x=1','path keeps query';
is $r->{path_only}, '/a.gif',    'path_only strips query';
is $r->{status},    200,         'status';
is $r->{bytes},     2326,        'bytes numeric';
is $r->{agent},     'Mozilla/4.08', 'user agent';
is $r->{level},     'INFO',      '2xx -> INFO';
# 13:55:36 -0700 == 20:55:36 UTC
is $r->{epoch}, 971211336, 'timezone offset applied to epoch';

my $common = parse_line('10.0.0.1 - - [01/Jan/2026:00:00:00 +0000] "HEAD / HTTP/1.1" 404 -');
ok $common, 'common log format (no referer/agent) parses';
is $common->{bytes}, 0,      'dash bytes -> 0';
is $common->{level}, 'WARN', '4xx -> WARN';
is parse_line('10.0.0.1 - - [01/Jan/2026:00:00:00 +0000] "GET / HTTP/1.1" 502 1')->{level},
   'ERROR', '5xx -> ERROR';

# --- app --------------------------------------------------------------------
$r = parse_line('2026-03-03T14:02:11.250+02:00 warning [billing] charge failed user=42 note="two words"');
is $r->{format},    'app',     'detects app';
is $r->{level},     'WARN',    'WARNING normalised to WARN';
is $r->{component}, 'billing', 'component';
is $r->{kv}{user},  '42',      'kv extraction';
is $r->{kv}{note},  'two words', 'quoted kv value';
is $r->{epoch}, 1772539331, 'ISO offset converted to UTC epoch';
is parse_line('2026-03-03 14:02:11 CRITICAL boom')->{level}, 'ERROR', 'CRITICAL -> ERROR, no component';

# --- syslog -----------------------------------------------------------------
$r = parse_line('Mar  3 14:02:11 web01 sshd[1234]: Failed password for root from 10.0.0.5 port 22');
is $r->{format},  'syslog', 'detects syslog';
is $r->{host},    'web01',  'host';
is $r->{program}, 'sshd',   'program';
is $r->{pid},     1234,     'pid';
is $r->{level},   'WARN',   'failure wording -> WARN';
is parse_line('Mar 13 01:00:00 h sudo: ok')->{pid}, undef, 'pid optional';

# --- edge cases -------------------------------------------------------------
is parse_line(''),            undef, 'blank line skipped';
is parse_line('# comment'),   undef, 'comment skipped';
is parse_line('total junk'),  undef, 'junk not parsed';
is parse_line($line, 'syslog'), undef, 'forced format does not fall back';
eval { parse_line('x', 'nope') };
like $@, qr/Unknown format/, 'unknown format dies';

my ($recs, $bad) = parse_lines([ $line, "junk\n", "\n", "# c\n",
    "Mar  3 14:02:11 web01 cron: hi\n" ]);
is scalar @$recs, 2, 'parse_lines collects records';
is $bad, 1, 'parse_lines counts unparsed (ignoring blanks/comments)';

open my $fh, '<', "$FindBin::Bin/../examples/access.log" or die $!;
($recs, $bad) = parse_lines($fh);
is scalar @$recs, 14, 'example access.log: 14 records';
is $bad, 1, 'example access.log: 1 garbage line';

done_testing;
