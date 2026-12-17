# Third-party notices

spo ships the following files written by others. Each keeps its own licence;
none of them is covered by the licences in `LICENSE`.

## three.js

- **File:** `src/spo/viewer/vendor/three.min.js` (r147), used by the installation form's 3D view
- **Licence:** MIT

```
The MIT License

Copyright 2010-2022 Three.js Authors

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in
all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN
THE SOFTWARE.
```

## Building Element Ontology (BEO)

- **File:** `src/spo/resources/vendor/beo/beo.ttl`: BEO v0.1.0 (27 Dec 2018) by Pieter Pauwels, from
  https://pi.pauwel.be/voc/buildingelement/ontology.ttl. Unchanged apart from line endings.
- **Licence:** Creative Commons Attribution 1.0 (CC BY 1.0),
  https://creativecommons.org/licenses/by/1.0/

## Brick Schema

- **File:** `src/spo/resources/vendor/brick/brick-sensor-classes-1.4.4.json`: the sensor classes and
  quantities of Brick 1.4.4, extracted from the release's `Brick.ttl`
  (https://github.com/BrickSchema/Brick/releases/download/v1.4.4/Brick.ttl) by
  `tools/extract_brick_sensors.py`
- **Licence:** BSD 3-Clause

```
Copyright (c) 2016-2026, Brick Consortium, Inc.
All rights reserved.

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions
are met:

  1. Redistributions of source code must retain the above copyright
     notice, this list of conditions and the following disclaimer.

  2. Redistributions in binary form must reproduce the above
     copyright notice, this list of conditions and the following
     disclaimer in the documentation and/or other materials provided
     with the distribution.

  3. Neither the name of the copyright holder nor the names of any
     contributors may be used to endorse or promote products derived
     from this software without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS
"AS IS" AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT
LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR
A PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT
HOLDER OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL,
SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT
LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE,
DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY
THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT
(INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE
OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
```

## QUDT

- **File:** `src/spo/resources/vendor/qudt/qudt-units-3.5.0.json`: units and quantity kinds of QUDT 3.5.0,
  extracted from `qudt_unit.ttl` by `tools/extract_qudt_units.py`
- **File:** `src/spo/resources/vendor/qudt/qudt-quantity-kinds-3.5.0.json`: quantity kinds of QUDT 3.5.0
  (applicable units, broader / specialisation / exact-match links, deprecation), extracted from
  `vocab/quantitykinds/VOCAB_QUDT-QUANTITY-KINDS-ALL.ttl` of the release asset
  https://github.com/qudt/qudt-public-repo/releases/download/v3.5.0/qudt-public-repo-3.5.0.zip
  by `tools/extract_qudt_quantity_kinds.py`
- **Licence:** "The QUDT Ontologies are issued under a Creative Commons Attribution 4.0
  International License (CC BY 4.0), available at https://creativecommons.org/licenses/by/4.0/.
  Attribution should be made to QUDT.org"

The extract keeps QUDT's UCUM codes, so QUDT's UCUM notice applies as well:

```
This product includes all or a portion of the UCUM table, UCUM codes, and UCUM definitions
or is derived from it, subject to a license from Regenstrief Institute, Inc. and The UCUM Organization.
Your use of the UCUM table, UCUM codes, UCUM definitions also is subject to this license,
a copy of which is available at http://unitsofmeasure.org.
The current complete UCUM table, UCUM Specification are available for download at http://unitsofmeasure.org.
The UCUM table and UCUM codes are copyright © 1995-2009, Regenstrief Institute, Inc. and the Unified Codes for Units of Measures (UCUM) Organization.
All rights reserved.
THE UCUM TABLE (IN ALL FORMATS), UCUM DEFINITIONS, AND SPECIFICATION ARE PROVIDED 'AS IS.' ANY EXPRESS OR IMPLIED WARRANTIES ARE DISCLAIMED,
INCLUDING, BUT NOT LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE.
```

## FZK-Haus

- **File:** `data/raw/AC20-FZK-Haus-Sensor-Outdoor.ifc`: the FZK-Haus sample model of the
  Karlsruhe Institute of Technology (KIT), with sensors added for this project
- **Licence:** not stated here; ask KIT before reusing the model outside this project.
