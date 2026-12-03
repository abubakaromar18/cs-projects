# Text Processing Toolkit -- pure Perl, core modules only.
PERL ?= perl

.PHONY: test demo lint
test:
	prove -l -v t

demo:
	$(PERL) bin/logkit examples/access.log
	$(PERL) bin/logkit -n 3 examples/app.log examples/auth.log

lint:
	for f in lib/LogKit/*.pm bin/logkit; do $(PERL) -Ilib -c $$f || exit 1; done
