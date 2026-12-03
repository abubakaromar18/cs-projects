use strict;
use warnings;
use Test::More;
use FindBin;

# End-to-end tests: run bin/logkit as a subprocess, exactly as a user would.
my $root = "$FindBin::Bin/..";
my $bin  = "$root/bin/logkit";
my $ex   = "$root/examples";

sub run {
    my (@args) = @_;
    my $cmd = join ' ', map { "'$_'" } $^X, $bin, @args;
    my $out = `$cmd 2>&1`;
    return ($out, $? >> 8);
}

my ($out, $code) = run("$ex/access.log");
is $code, 0, 'report exits 0';
like $out, qr/Records:\s+14/, 'report printed';
like $out, qr/skipped 1 unrecognised/, 'warns about junk line';

($out, $code) = run('--where', 'status=^5', '--lines', "$ex/access.log");
is $code, 0, '--lines exits 0 on match';
is scalar(() = $out =~ /^\S+ - /mg), 2, '--lines prints 2 matching lines';

($out, $code) = run('--match', 'NOTHING_MATCHES_THIS', '--lines', "$ex/access.log");
is $code, 1, '--lines exits 1 with no matches (like grep)';

($out, $code) = run('-o', 'json', '-l', 'error', "$ex/app.log");
like $out, qr/"errors" : 3/, 'json output with level filter';

($out, $code) = run('-o', 'md', '-f', 'syslog', "$ex/auth.log");
like $out, qr/## Top programs/, 'markdown output';

($out, $code) = run('-o', 'xml', "$ex/app.log");
isnt $code, 0, 'bad output kind fails';
like $out, qr/Unknown --output/, 'explains bad output kind';

($out, $code) = run('--where', 'nonsense', "$ex/app.log");
isnt $code, 0, 'bad --where fails';

($out, $code) = run('--help');
is $code, 0, '--help exits 0';
like $out, qr/Usage: logkit/, 'usage text';

done_testing;
