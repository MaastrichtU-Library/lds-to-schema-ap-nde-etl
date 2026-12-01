"""Namespaces used throughout the conversion."""

from rdflib import Namespace
from rdflib.namespace import RDF, XSD

O = Namespace("http://omeka.org/s/vocabs/o#")
SDO = Namespace("https://schema.org/")
DCTERMS = Namespace("http://purl.org/dc/terms/")
BIBO = Namespace("http://purl.org/ontology/bibo/")
CC = Namespace("http://creativecommons.org/ns#")
EDTF = Namespace("http://id.loc.gov/datatypes/edtf/")
SH = Namespace("http://www.w3.org/ns/shacl#")

# Prefixes the config may use in CURIEs. The config can add its own under `prefixes`.
DEFAULT_PREFIXES: dict[str, str] = {
    "schema": str(SDO),
    "o": str(O),
    "dcterms": str(DCTERMS),
    "dc": str(DCTERMS),  # the LDS dump binds `dc:` to DC Terms
    "bibo": str(BIBO),
    "cc": str(CC),
    "rdf": str(RDF),
    "xsd": str(XSD),
}

__all__ = ["O", "SDO", "DCTERMS", "BIBO", "CC", "EDTF", "SH", "RDF", "XSD", "DEFAULT_PREFIXES"]
