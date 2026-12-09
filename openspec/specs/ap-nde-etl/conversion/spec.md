# ap-nde-etl/conversion Specification

## Purpose

Defines how Book items in a Linked DataSets (LDS) RDF dump are converted into SCHEMA-AP-NDE (v1.11) compliant records: which items are selected, how they are identified, and how each field's values are reshaped.

## Requirements

### Requirement: Item selection by resource template
The conversion SHALL select only items whose `o:resource_template` has an `o:label` that matches a template configured for conversion (in this iteration: `Book`). All other resources in the dump SHALL NOT appear as records in the output. Media, license items and value labels MAY be read for lookups.

#### Scenario: Only Book items become records
- **WHEN** the dump contains Book items, a `cc:License` item, item sets and media
- **THEN** the output contains a `schema:CreativeWork` record for each Book item that has an ARK, and no records for the other resources

#### Scenario: Class alone does not select
- **WHEN** an item is typed `schema:Book` but uses a resource template that is not configured
- **THEN** that item is not converted

### Requirement: Profile-only output
The output SHALL contain only SCHEMA-AP-NDE classes and properties produced by the configured mapping. Unmapped source fields and all Omeka `o:*` triples SHALL be dropped. All schema.org terms SHALL use the `https://schema.org/` namespace.

#### Scenario: Unmapped field dropped
- **WHEN** a Book item has `schema:publisher` and `schema:bookEdition` values
- **THEN** neither property appears in the output

#### Scenario: Literal isPartOf not passed through
- **WHEN** a Book item has a literal `schema:isPartOf` value
- **THEN** that literal does not appear in the output

### Requirement: Record typing
Each record SHALL be typed with both `schema:CreativeWork` and the template's specific schema.org class (`schema:Book`).

#### Scenario: Book record types
- **WHEN** a Book item is converted
- **THEN** its record has `rdf:type` `schema:CreativeWork` and `schema:Book`

### Requirement: ARK-based subject URIs
A record's subject SHALL be `https://n2t.net/` concatenated with the first `dc:identifier` value (in source document order) that starts with `ark:/`. The ARK string SHALL also be emitted as a plain `schema:identifier` value. Every occurrence of the item's Omeka API URI in the output SHALL be replaced by this URI. Items without such an identifier SHALL be skipped and reported.

#### Scenario: ARK becomes subject
- **WHEN** item `/api/items/6343` has `dc:identifier "ark:/27364/d11fcd5"`
- **THEN** its record subject is `<https://n2t.net/ark:/27364/d11fcd5>` and it has `schema:identifier "ark:/27364/d11fcd5"`

#### Scenario: Item without ARK skipped
- **WHEN** a Book item has no `dc:identifier` starting with `ark:/`
- **THEN** no record is emitted for it, and the run report lists it as skipped

#### Scenario: Non-ARK identifiers ignored for the subject
- **WHEN** an item has `dc:identifier` values `"MU 123"` and `"ark:/27364/abc"`
- **THEN** the subject is `<https://n2t.net/ark:/27364/abc>`

### Requirement: Language tagging
Every literal that SCHEMA-AP-NDE requires to be language-tagged (`name`, `description`, `abstract`, `size`, and the `name` of term nodes) SHALL keep its source language tag if it has one, and otherwise SHALL be tagged with the configured `default_language`. The book's `inLanguage` SHALL NOT influence the tag.

#### Scenario: Untagged literal gets default language
- **WHEN** `default_language` is `en` and a name is `"Gerardi Mercatoris Atlas …"^^xsd:string`
- **THEN** the output name is `"Gerardi Mercatoris Atlas …"@en`

#### Scenario: Existing tag preserved
- **WHEN** a description in the source is `"Verscheen driemaandelijks"@nl`
- **THEN** the output description is `"Verscheen driemaandelijks"@nl`

#### Scenario: inLanguage ignored
- **WHEN** a Book has `schema:inLanguage` Latin and an untagged name, and `default_language` is `en`
- **THEN** the name is tagged `@en`

### Requirement: Duplicate values per language
The conversion SHALL apply these fixed rules, in source document order, after language tagging:
- record `name`: only the first value per language SHALL be kept;
- `size`: all values per language SHALL be joined with `" ; "` into one value;
- term node `name`: only the first label per language SHALL be kept.

Every dropped value SHALL be listed in the run report.

#### Scenario: First name kept
- **WHEN** item 101000 has names `"L. Ivnii Moderati Colvmellae de re rvstica libri XII"` then `"Eiusdem de arboribus liber separatus ab alijs."`, both untagged
- **THEN** the record has exactly one name, `"L. Ivnii Moderati Colvmellae de re rvstica libri XII"@en`, and the run report lists the dropped second name

#### Scenario: Size joined in ISBD style
- **WHEN** item 101000 has `bibo:shortDescription` values `"498 p."` then `"in-8"`
- **THEN** the record has `schema:size "498 p. ; in-8"@en`

#### Scenario: First term label kept
- **WHEN** `<http://www.geonames.org/2759794>` has labels `"Amsterdam"` then `"Amsterodami"`
- **THEN** the Place node's name is `"Amsterdam"@en`

### Requirement: Creators
The source fields `author`, `illustrator`, `editor`, `translator`, `manufacturer` and `contributor` SHALL each map to flat `schema:creator` values, without `Role` nodes. The creator node's type SHALL follow the configured per-field default: `schema:Person` for author, illustrator, editor and translator. For manufacturer and contributor the type is omitted. Every creator node SHALL have a `name`.

#### Scenario: Author with authority URI
- **WHEN** a Book has `schema:author <http://www.wikidata.org/entity/Q6353>` and the dump has `<http://www.wikidata.org/entity/Q6353> o:label "Gerard Mercator"`
- **THEN** the record has a `schema:creator` node typed `schema:Person` with `schema:name "Gerard Mercator"@en` and `schema:sameAs <http://www.wikidata.org/entity/Q6353>`

#### Scenario: Printer without type
- **WHEN** a Book has `schema:manufacturer <http://www.wikidata.org/entity/Q983261>`
- **THEN** the record has a `schema:creator` node with a name and `sameAs`, and no `rdf:type`

#### Scenario: Literal creator
- **WHEN** a Book has `schema:author "Jansz, Jan"`
- **THEN** the record has a `schema:creator` node typed `schema:Person` with `schema:name "Jansz, Jan"@en` and no `sameAs`

### Requirement: Term nodes
Values of `locationCreated` and `contentLocation` SHALL become `schema:Place` nodes. Values of `keywords` (mapped to `about`) and `genre` SHALL become `schema:DefinedTerm` nodes. A term node built from a URI value SHALL carry `schema:sameAs` with the canonical URI and a `name` from that URI's labels in the dump. A node built from a literal value SHALL carry only a `name`.

#### Scenario: Place from GeoNames
- **WHEN** a Book has `schema:locationCreated <http://www.geonames.org/2759794>`
- **THEN** the record has `schema:locationCreated` → a `schema:Place` node with `schema:name "Amsterdam"@en` and `schema:sameAs <http://www.geonames.org/2759794>`

#### Scenario: Keyword as DefinedTerm in about
- **WHEN** a Book has `schema:keywords "Roman villas"`
- **THEN** the record has `schema:about` → a `schema:DefinedTerm` node with `schema:name "Roman villas"@en`

### Requirement: Unlabelled term URIs
If a term URI has no label in the dump, the term node's `name` SHALL be the URI string tagged `und`, and the case SHALL be listed in the run report.

#### Scenario: Unlabelled URI
- **WHEN** a genre URI has no `o:label` in the dump
- **THEN** the DefinedTerm node's name is the URI string tagged `und`, and the run report lists the URI

### Requirement: Deterministic term node identifiers
Term node identifiers SHALL be identical across repeated runs on the same input and config.

#### Scenario: Deterministic output
- **WHEN** the same input is converted twice with the same config
- **THEN** both outputs are identical

### Requirement: Authority URI canonicalisation
Authority URIs SHALL be rewritten to the form used by the NDE Network of Terms before being used in `sameAs` or `license`: Wikidata to `http://www.wikidata.org/entity/Qn`, Creative Commons licenses to `http://creativecommons.org/…/` without `deed.*` suffixes, and GeoNames to `http://www.geonames.org/{id}`. LoC, VIAF and STCN URIs SHALL be left unchanged.

#### Scenario: Wikidata wiki URL
- **WHEN** a value is `<https://www.wikidata.org/wiki/Q260921>`
- **THEN** the output uses `<http://www.wikidata.org/entity/Q260921>`

#### Scenario: CC license with https and deed
- **WHEN** a license resolves to `https://creativecommons.org/licenses/by/4.0/deed.nl`
- **THEN** the output license is `<http://creativecommons.org/licenses/by/4.0/>`

#### Scenario: GeoNames canonical form untouched
- **WHEN** a value is `<http://www.geonames.org/2759794>`
- **THEN** the output uses `<http://www.geonames.org/2759794>`

#### Scenario: GeoNames sws form
- **WHEN** a value is `<https://sws.geonames.org/12500996/>`
- **THEN** the output uses `<http://www.geonames.org/12500996>`

#### Scenario: GeoNames https web form with name suffix
- **WHEN** a value is `<https://www.geonames.org/2759794/amsterdam.html>`
- **THEN** the output uses `<http://www.geonames.org/2759794>`

### Requirement: Identifiers
`schema:isbn` values SHALL become `schema:identifier` → `schema:PropertyValue` with `schema:propertyID "ISBN"` and `schema:value`. Literal `schema:itemLocation` values SHALL become `schema:identifier` → `schema:PropertyValue` with `schema:propertyID "call number"`. URI values of `itemLocation` SHALL be dropped.

#### Scenario: Call number
- **WHEN** a Book has `schema:itemLocation "MU KPA 121"` and `schema:itemLocation <http://www.geonames.org/12500996>`
- **THEN** the record has one PropertyValue identifier with propertyID `"call number"` and value `"MU KPA 121"`, and no output refers to the GeoNames URI

#### Scenario: ISBN
- **WHEN** a Book has `schema:isbn "9789012345678"`
- **THEN** the record has a PropertyValue identifier with propertyID `"ISBN"` and value `"9789012345678"`

### Requirement: Dates
`o:modified` SHALL become exactly one `schema:sdDatePublished` typed `xsd:dateTime`. `schema:datePublished` SHALL become at most one `schema:dateCreated`: typed single dates (`xsd:gYear`, `xsd:gYearMonth`, `xsd:date`) are kept, plain `YYYY`, `YYYY-MM` and `YYYY-MM-DD` strings are typed accordingly, and intervals or uncertain values are typed `edtf:EDTF`. Values that cannot be interpreted SHALL be dropped and reported.

#### Scenario: Year kept
- **WHEN** a Book has `schema:datePublished "1628"^^xsd:gYear`
- **THEN** the record has `schema:dateCreated "1628"^^xsd:gYear`

#### Scenario: Interval as EDTF
- **WHEN** a Book has `schema:datePublished "1620/1625"`
- **THEN** the record has `schema:dateCreated "1620/1625"^^<http://id.loc.gov/datatypes/edtf/EDTF>`

#### Scenario: Record change date
- **WHEN** a Book has `o:modified "2025-11-06T21:20:10+00:00"^^xsd:dateTime`
- **THEN** the record has `schema:sdDatePublished "2025-11-06T21:20:10+00:00"^^xsd:dateTime`

### Requirement: Dataset membership
Every record SHALL have `schema:isPartOf` with the configured dataset URI, and the output SHALL type that URI as `schema:Dataset`.

#### Scenario: isPartOf the dataset
- **WHEN** the dataset URI is `https://n2t.net/ark:/27364/dset1`
- **THEN** each record has `schema:isPartOf <https://n2t.net/ark:/27364/dset1>` and the output contains `<https://n2t.net/ark:/27364/dset1> a schema:Dataset`

### Requirement: IIIF manifest as associated media
If an IIIF manifest URL template is configured and the record's item has at least one media item, the record SHALL have exactly one `schema:associatedMedia` value: the manifest URI built from the template. The manifest node SHALL have the IIIF Presentation 3 `schema:encodingFormat` and exactly one resolved `schema:license` URI.

#### Scenario: Manifest is the only associated media
- **WHEN** an IIIF manifest template `https://…/iiif/3/{item_id}/manifest` is configured and Book item 18646 has 53 media items
- **THEN** the record `<https://n2t.net/ark:/27364/d137vqG>` has exactly one associatedMedia value, `<https://…/iiif/3/18646/manifest>`, with the IIIF encodingFormat and a license

#### Scenario: Item without media
- **WHEN** a Book item has no media
- **THEN** its record has no associatedMedia, and no license event is reported for it

#### Scenario: No manifest template configured
- **WHEN** the config has no IIIF manifest template
- **THEN** no record has associatedMedia

### Requirement: No per-media nodes
Individual Omeka media items SHALL NOT be emitted. The output SHALL contain no `associatedMedia` blank nodes, no `schema:ImageObject` or `schema:MediaObject` nodes, and no `schema:contentUrl` or `schema:thumbnailUrl`.

#### Scenario: No nodes for individual media
- **WHEN** a Book item has media items with `o:original_url` values
- **THEN** the output contains no associatedMedia blank node, no ImageObject or MediaObject, and no contentUrl or thumbnailUrl


### Requirement: License resolution
The manifest license SHALL be resolved from the item's `schema:license` values, first match wins: (1) a URI, canonicalised and then looked up in the configured license map; (2) a URI of a license item in the dump, via its `cc:attributionURL`, canonicalised; (3) a literal looked up in the license map; (4) otherwise the configured `default_media_license`. Every use of the default SHALL be reported.

#### Scenario: Wikidata license mapped
- **WHEN** a Book has `schema:license <https://www.wikidata.org/wiki/Q20007257>` and the license map maps `http://www.wikidata.org/entity/Q20007257` to `http://creativecommons.org/licenses/by/4.0/`
- **THEN** its manifest license is `<http://creativecommons.org/licenses/by/4.0/>`

#### Scenario: License via Omeka license item
- **WHEN** an item's license is `<…/api/items/2214>` and that item has `cc:attributionURL <https://creativecommons.org/licenses/by/4.0/>`
- **THEN** its manifest license is `<http://creativecommons.org/licenses/by/4.0/>`

#### Scenario: No license
- **WHEN** a Book with media has no `schema:license` and `default_media_license` is `http://rightsstatements.org/vocab/UND/1.0/`
- **THEN** its manifest license is `<http://rightsstatements.org/vocab/UND/1.0/>` and the run report lists the item
