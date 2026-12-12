# SwitchBot v3.0 Rev A — Hardware & Release Automation
PYTHON  ?= python3
VERSION ?= v3.0-revA

.PHONY: help check-parts fab fab-offline release clean-dist

help:
	@echo "make check-parts   verify all SMT LCSC part numbers live against JLCPCB catalog"
	@echo "make fab           run live partcheck, ERC/DRC, Gerbers/drills, JLCPCB BOM/CPL, renders"
	@echo "make fab-offline   same as 'make fab' skipping network LCSC lookup"
	@echo "make release       package verified fab outputs into dist/switchbot-$(VERSION).zip"
	@echo "make clean-dist    remove dist/ release artifacts"

check-parts:
	$(PYTHON) hardware/scripts/partcheck.py

fab:
	$(PYTHON) hardware/scripts/build_fab.py

fab-offline:
	$(PYTHON) hardware/scripts/build_fab.py --offline

release:
	$(PYTHON) hardware/scripts/package_release.py --version $(VERSION)

clean-dist:
	rm -rf dist
