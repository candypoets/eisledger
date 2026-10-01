"""Summarize retained Codex traces using thread maxima, with incomplete usage explicit."""
import json
import sys
from eisledger.codex_usage import summarize

if __name__ == '__main__':
    print(json.dumps(summarize(sys.argv[1:]), indent=2))
