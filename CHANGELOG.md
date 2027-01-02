# Changelog

## [Unreleased]
- The code explorer uses short labels and compares ten languages, including Go, Kotlin, Pascal Script and Rust.
- Runtime benchmarks open with LuaJIT, followed by Uxn. The January 2 results include the faster recursive function calls and explain what the test measures.
- Ziran’s footer now keeps the project tagline without the company and individual credits.
- The benchmark page compares SQLite, PostgreSQL, MySQL, MariaDB and DuckDB in Ziran apps with native C programs.
- The React Native report counts React Native on Android and has a new measurement. What is for iOS alone has its own list with its number and is marked as not measured.
- SQLite has one coverage report for SQL, extensions and the C API, with the cause of each failing and untested check. Each other database has one report too, and a C function counts once there: it passes when it links and a test program calls it. SQLite checks that exist only on Windows or only for debugging run there. Database and x86 reports can search their checks again.
- The CUI Lua gallery now draws the wave chart with numeric samples.
- Shader coverage now checks WGSL buffer views, subgroup election and external textures against Tint alongside the GLSL results.
- The website now owns the public pages, galleries, coverage reports and publishing tools separately from the SDK.
