.PHONY: setup sync test analyse chart chart-interactive indicators clean help

TICKER   ?= AMZN
END_DATE ?=
ARGS     ?=

# Build end-date flag if set
ifneq ($(END_DATE),)
  DATE_FLAG := --end-date $(END_DATE)
else
  DATE_FLAG :=
endif

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | \
		awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-20s\033[0m %s\n", $$1, $$2}'

setup: ## Create venv and install all dependencies (first time)
	uv sync

sync: ## Update venv to match pyproject.toml
	uv sync

test: ## Run tests
	uv run pytest tools/tests/ -v

analyse: ## Run full portfolio analysis (ARGS= for extra flags, END_DATE= for past date)
	uv run python tools/analyse_portfolio.py portfolio/ $(DATE_FLAG) $(ARGS)

indicators: ## Compute indicators for one ticker (TICKER=AMZN, END_DATE=2026-01-15)
	uv run python tools/indicators.py $(TICKER) $(DATE_FLAG) $(ARGS)

chart: ## Generate static PNG chart (TICKER=AMZN)
	uv run python tools/chart.py $(TICKER)

chart-interactive: ## Generate interactive HTML chart (TICKER=AMZN)
	uv run python tools/chart_interactive.py $(TICKER)

summary: ## Print portfolio summary table
	uv run python .claude/skills/portfolio-analysis/scripts/summarise.py

clean: ## Remove all generated output (keeps cache)
	rm -f output/*.json output/*.png output/*.html

clean-cache: ## Remove cached price data
	rm -rf output/.cache

clean-all: clean clean-cache ## Remove all output and cache
