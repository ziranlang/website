# Ziran website

This repository owns the ziran.run pages, assets, measurements for display,
generators, gallery templates, publishing checks and deployment code. The
[SDK](https://git.waozi.xyz/ziran/ziran) pins it at `website/`. The SDK
supplies the compiler, example programs, raw test inputs and Node toolchain.
Run the following from the SDK root after installing its pinned dependencies.
The validation tests read the pinned `tests/coverage` repository and historical
SDK measurements, including the history retained by the `v0.14.2` tag.
`tools/native-env` supplies the native package paths used by the compiler.

```sh
sh tools/native-env python3 -B -m unittest discover -s website/scripts
python3 website/scripts/site_reports.py render --keep-stale
python3 website/scripts/site_assets.py
python3 website/scripts/site_core.py
python3 website/scripts/site_links.py
```

Commit website changes here before updating the SDK pin. The SDK publication
job builds that exact pair of revisions. Only `site/` is served. The publisher
checks the pin and recorded inputs before it can deploy. See the
[page guide](site/README.md) for individual generators and measurements.
