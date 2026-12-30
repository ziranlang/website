#!/usr/bin/env python3
"""Embed the checked-out public reader. Run with --check to reject stale outputs."""
import sys
from pathlib import Path

from site_header import site_header
from site_zx_examples import appendix

from site_paths import SDK as ROOT
sys.path.insert(0, str(ROOT / 'spec/zx-spec/web'))
from build import publish

HEAD = '''<link rel="canonical" href="https://ziran.run/zx">
  <link rel="icon" href="assets/logo-capybara.png" type="image/png">
  <script src="assets/header.js"></script><link rel="stylesheet" href="assets/header.css">
  <link rel="stylesheet" href="styles.css"><link rel="stylesheet" href="assets/syntax.css">
  <script defer data-manual src="assets/syntax.js"></script>'''

if __name__ == '__main__':
    publish(ROOT / 'website/site', ROOT / 'modules/print', HEAD, site_header('zx'), appendix)
