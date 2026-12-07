# Changelog

## [1.0.0](https://github.com/MusicalForm/musicalform/compare/v0.4.0...v1.0.0) (2026-12-07)


### ⚠ BREAKING CHANGES

* **cli:** `musicalform validate -j` and `-d` are removed; use `musicalform extract` for TiLiA JSON exports.

### Features

* adds datapackage.py for resource descriptors and datapackage ZIPs ([b524546](https://github.com/MusicalForm/musicalform/commit/b524546ee6e9524ce842c383f554fc3030d0c0d4))
* adds the form label table built from TiLiA JSON exports ([bed7a8d](https://github.com/MusicalForm/musicalform/commit/bed7a8d11936cd2601062a1d35fc6b9fd00eb1b6))
* **cli:** adds the extract command and removes -j/-d from validate ([c618216](https://github.com/MusicalForm/musicalform/commit/c6182160951c9fe87c0889b3b3ed945ea4ac262e))
* **extract:** writes CSV tables when -o is given the suffix .csv ([273f230](https://github.com/MusicalForm/musicalform/commit/273f230c8e8337cef334b76626e0f492489e2e75))
* **schema:** adds draft Table Schema for the form label table ([6a781d5](https://github.com/MusicalForm/musicalform/commit/6a781d54fe38820e84f3881cab44abba88e4e1b4))
* **validate:** prints the parsed label with the indentation that black gives a nested call ([0d1a928](https://github.com/MusicalForm/musicalform/commit/0d1a928b1e9c04ca8c94d2e8a04b8e040d21f11a))
* **validate:** writes an HTML parsing history for each label that does not parse ([ecc1dbf](https://github.com/MusicalForm/musicalform/commit/ecc1dbf4102a9a5bd2f8fa72c57b4bbb94ae23d1))


### Bug Fixes

* **core:** renders the certainty mark ? in FormLabel.to_label ([d433a27](https://github.com/MusicalForm/musicalform/commit/d433a27c88cc344b32a4c0249615eb2d43ac8a81))
* reports an empty label as "empty label" without calling the parser ([a788f29](https://github.com/MusicalForm/musicalform/commit/a788f290490f4a6a9defafdb81583f4a9926fbca))
* **schema:** allows an empty form_label for labels that do not parse ([9736d4a](https://github.com/MusicalForm/musicalform/commit/9736d4a5d4384a4c21683853a4f27b0b29442474))
* **schema:** allows negative numbers in length_in_measures ([409833b](https://github.com/MusicalForm/musicalform/commit/409833bffd366fd3278774edecb646245a72420c))
* treats malformed TiLiA-like JSON as not a TiLiA export ([564be77](https://github.com/MusicalForm/musicalform/commit/564be7732c6f1076cd5bf9fcffca0c36f748174f))
* **validate:** parses label files like expressions and updates grammar/test_symbol ([19bf904](https://github.com/MusicalForm/musicalform/commit/19bf90439a5efd28c2f4238a64269260e84d0ca3))
* **validate:** writes tab-separated .tsv reports, exits 1 on unparsable labels, repairs grammar/validate.py ([ecf08b9](https://github.com/MusicalForm/musicalform/commit/ecf08b90d6b9430c818707f8b969bced527c735b))


### Reverts

* **schema:** rejects negative numbers in length_in_measures again ([00a2efd](https://github.com/MusicalForm/musicalform/commit/00a2efde053fcc35546e2931d8a7562fdd345c70))


### Documentation

* **cli:** states in the extract help that status 2 writes no file ([2cbc3a0](https://github.com/MusicalForm/musicalform/commit/2cbc3a06f6f1f2272aa5f436344e4166058f7a44))
* documents musicalform extract in README.md and grammar/README.md ([758fee5](https://github.com/MusicalForm/musicalform/commit/758fee5bd3fb329b5f2ba20d778f6959e21e713b))
* **extract:** calls the elements of a hierarchy timeline hierarchy components ([a40acdf](https://github.com/MusicalForm/musicalform/commit/a40acdf777003e1852962bf93171c3111383c435))
* names the label errors file after the file stem in README.md and the extract help ([21cc662](https://github.com/MusicalForm/musicalform/commit/21cc662ffefa9d1910bc75f4cf60e2f0896fe647))
* shortens the extract section and documents validate as an installed command ([27d6cd5](https://github.com/MusicalForm/musicalform/commit/27d6cd58979d4a7325d630e739f313dba6720c7d))

## [0.4.0](https://github.com/MusicalForm/musicalform/compare/v0.3.0...v0.4.0) (2026-11-30)


### Features

* **cli:** puts filename first and source_file last in concatenated validation reports ([d1d9d4f](https://github.com/MusicalForm/musicalform/commit/d1d9d4fd9e43c100882c6e9313fc47fef2b04092))
* **cli:** show help instead of an error when no input is given ([af36e44](https://github.com/MusicalForm/musicalform/commit/af36e44f3dbd1c1a101dfc7f19b399fa7eaf3248))
* **core:** implements FunctionalFusion in the same way as FunctionalTransformation (i.e., can come with or without subsequent function in the same label) ([2507277](https://github.com/MusicalForm/musicalform/commit/2507277b3ca979869f8a01abb5900a7a9b8e54a9))
* **grammar:** adds abbreviation "sec" for "section" ([4333c8a](https://github.com/MusicalForm/musicalform/commit/4333c8a5b2e3ac491033719599223f33adef9b8c))
* **grammar:** adds modseq type ([c9ffc3e](https://github.com/MusicalForm/musicalform/commit/c9ffc3e50b8d13bc1348ff9fa382f24390824df4))
* **grammar:** adds SpecificFunctions beginning (beg), middle (mid), and end ([3a360fd](https://github.com/MusicalForm/musicalform/commit/3a360fd246df07277f9f3a35b5bdf8aee31ea944))
* **grammar:** allows all ordinals from 0th -- 99th ([c4f8a49](https://github.com/MusicalForm/musicalform/commit/c4f8a49288af49ce809968031d76646c964a1eb5))
* **grammar:** allows the symbol _ in names ([f37794d](https://github.com/MusicalForm/musicalform/commit/f37794da4fa582524d1eccf4c4f553aa235e43c3))
* **grammar:** cad = cadential phrase; cadi = cadential idea ([1a73e3e](https://github.com/MusicalForm/musicalform/commit/1a73e3e4ddcfbdb1ffd19fb021d63e77e80d0f6b))
* **grammar:** differentiates between combinators (&gt;/) between two functions and at the end of the label ("rightwards") ([a5c3ad0](https://github.com/MusicalForm/musicalform/commit/a5c3ad0dfbc3ae458d62cce86fd9717ec707d4f1))
* **grammar:** implements combination operator & for material references ([70bab62](https://github.com/MusicalForm/musicalform/commit/70bab62452b058d99efb08944e84edac3386d7a1))
* **grammar:** includes the material $operators in the grammar ([1b451ea](https://github.com/MusicalForm/musicalform/commit/1b451eace5f2dfb0fbef88f598504c7b1b34a4c8))
* **grammar:** includes the term contrasting middle ([c2fa1cd](https://github.com/MusicalForm/musicalform/commit/c2fa1cd303af4505d00fefec228d91c392439f11))
* **grammar:** includes the term piece ([48a17e1](https://github.com/MusicalForm/musicalform/commit/48a17e155c9e8a6c8904a79da728c26f0597b9b1))
* **grammar:** now validation expects underscores instead of spaces ([cd51013](https://github.com/MusicalForm/musicalform/commit/cd510131f8070f831024bfa44dddb19dd28ebd6c))


### Bug Fixes

* **cli:** expand ~ in path arguments ([4cdb4fb](https://github.com/MusicalForm/musicalform/commit/4cdb4fb93cf808ee290eb1a6f54db0c8fe2128dc))
* **deps:** exclude DHParser 1.9.8 to keep installs working ([06f418a](https://github.com/MusicalForm/musicalform/commit/06f418a8623ba8f9a8d5224878942be2a14f06ec))
* **grammar:** removes movement (mvt) from SpecificFunction to Unit (was duplicated) ([6589619](https://github.com/MusicalForm/musicalform/commit/6589619a4224c62a105fe76b326fd694153b48f0))
* render material operators in a canonical order ([99e2c36](https://github.com/MusicalForm/musicalform/commit/99e2c36992049f4c8f786add44d47c49083025f2))
* **tilia:** match timeline kinds regardless of spelling ([1caf778](https://github.com/MusicalForm/musicalform/commit/1caf778aa7e7d66f6852d5873423c24a1213923e))


### Documentation

* **grammar:** adds TL;DR for updating the annotation standard ([b3ee5b1](https://github.com/MusicalForm/musicalform/commit/b3ee5b14444bd719900597946b908115085413e2))

## [0.3.0](https://github.com/MusicalForm/musicalform/compare/v0.2.0...v0.3.0) (2026-04-27)


### Features

* adds "musicalform convert" command by integrating functionality from the tilia_warp.py script ([848583b](https://github.com/MusicalForm/musicalform/commit/848583be9f6c2e457c6a6527771e58c871acc4e0))

## [0.2.0](https://github.com/MusicalForm/musicalform/compare/v0.1.0...v0.2.0) (2026-04-03)


### Features

* adds AnnotationLabel.from_string() constructor ([ca8a4b1](https://github.com/MusicalForm/musicalform/commit/ca8a4b1a5ac713e90c1202115a3dccd574410879))
* all objects consistently expose .to_label() which is used by .__str__() ([d693b44](https://github.com/MusicalForm/musicalform/commit/d693b446478e1928c099b3c72aaddf9162b21d91))
* enables subscripting AnnotationLabel using convenience method .get_form_label() ([d54fcd4](https://github.com/MusicalForm/musicalform/commit/d54fcd4316e74cfe6dceff9d248263d8c344eb02))
* FancyStrEnum members now have .alias property returning the shortest alias string ([c5d4ee8](https://github.com/MusicalForm/musicalform/commit/c5d4ee8bf9e5fc83a33c9cfcbb94843efdaf06cf))


### Bug Fixes

* prevents warning due to unhandled key "Name" ([efa2511](https://github.com/MusicalForm/musicalform/commit/efa2511eba60eae355b911dc701cdb1d77aa1614))

## 0.1.0 (2026-03-27)


### Features

* sets up CI workflow running tests and using Release Please for automatic version release ([af5812a](https://github.com/MusicalForm/musicalform/commit/af5812ae51f492663dae49d640e7efe12fee0410))


### Bug Fixes

* corrects setup for Release Please! ([e058971](https://github.com/MusicalForm/musicalform/commit/e0589716ed672090a8fb4c63adb8704e6f08d6f4))
