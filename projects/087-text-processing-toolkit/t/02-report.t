use strict;
use warnings;
use Test::More;
use FindBin;
use lib "$FindBin::Bin/../lib";
use JSON::PP ();
use LogKit::Parser qw(parse_lines);
use LogKit::Report qw(summarize top_n message_signature filter_records
                      render_text render_markdown render_json);

sub load {
    my ($name) = @_;
    open my $fh, '<', "$FindBin::Bin/../examples/$name" or die $!;
    my ($r) = parse_lines($fh);
    return $r;
}

# --- top_n ------------------------------------------------------------------
is_deeply [ top_n({ a => 1, b => 3, c => 3, d => 2 }, 3) ],
          [ [ b => 3 ], [ c => 3 ], [ d => 2 ] ], 'top_n sorts by count then key';
is scalar(() = top_n({ a => 1 }, 10)), 1, 'top_n with n > keys';

# --- message_signature -------------------------------------------------------
is message_signature('Failed for root from 10.0.0.5 port 22'),
   'Failed for root from <IP> port <N>', 'IP and number tokens';
is message_signature('addr 0xDEADbeef x="a b"'), 'addr <HEX> x=<STR>', 'hex and quoted';

# --- summarize access log ---------------------------------------------------
my $access = load('access.log');
my $s = summarize($access, top => 3);
is $s->{total},  14, 'total';
is $s->{errors}, 2,  'two 5xx errors';
is $s->{error_rate}, 14.29, 'error rate %';
is_deeply $s->{status}, { '2xx' => 8, '4xx' => 4, '5xx' => 2 }, 'status classes';
is $s->{bytes}, 145940, 'bytes summed';
is_deeply $s->{top_ips}[0], [ '192.0.2.10', 6 ], 'top ip';
is $s->{top_paths}[0][0], '/login', 'top path';
is scalar @{ $s->{top_ips} }, 3, 'top limited to 3';
is $s->{first_seen}, '2026-12-02T09:01:12Z', 'first seen';
is $s->{last_seen},  '2026-12-02T11:30:45Z', 'last seen';
is_deeply $s->{per_hour},
  [ [ '2026-12-02 09:00', 8 ], [ '2026-12-02 10:00', 4 ], [ '2026-12-02 11:00', 2 ] ],
  'hourly histogram';

# --- summarize mixed app + syslog --------------------------------------------
my $mixed = [ @{ load('app.log') }, @{ load('auth.log') } ];
$s = summarize($mixed);
is_deeply $s->{formats}, { app => 8, syslog => 7 }, 'format breakdown';
is $s->{errors}, 3, 'ERROR + CRITICAL counted';
is $s->{top_programs}[0][0], 'sshd', 'top program';
ok( (grep { $_->[0] eq 'charge failed user=<N> amount=<N> reason=<STR>' && $_->[1] == 2 }
     @{ $s->{top_messages} }), 'similar messages grouped' );

# --- filters ----------------------------------------------------------------
is scalar @{ filter_records($access, match => 'POST') }, 3, 'match';
is scalar @{ filter_records($access, exclude => 'Mozilla') }, 6, 'exclude';
is scalar @{ filter_records($access, level => 'warn') }, 6, 'min level WARN';
is scalar @{ filter_records($access, field => { status => '^5' }) }, 2, 'field filter';
is scalar @{ filter_records($mixed, field => { user => '^42$' }) }, 2, 'kv field filter';
is scalar @{ filter_records($access, match => 'GET', field => { ip => '^198' }) }, 3,
   'filters combine with AND';
eval { filter_records($access, level => 'LOUD') };
like $@, qr/Unknown level/, 'bad level dies';

# --- renderers ---------------------------------------------------------------
$s = summarize($access);
my $txt = render_text($s);
like $txt, qr/Records:\s+14/,         'text: records';
like $txt, qr/Bytes sent:\s+142\.5 KB/, 'text: human bytes';
like $txt, qr/09:00\s+8 #{30}/,        'text: histogram bar';
my $md = render_markdown($s);
like $md, qr/^# Log Report/m,          'markdown heading';
like $md, qr/\| 6 \| `192\.0\.2\.10` \|/, 'markdown table row';
my $decoded = JSON::PP::decode_json(render_json($s));
is $decoded->{total}, 14, 'json round-trips';

is summarize([])->{error_rate}, 0, 'empty input is safe';
like render_text(summarize([])), qr/Records:\s+0/, 'empty render';

done_testing;
