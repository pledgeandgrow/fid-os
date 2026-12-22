// import source x from "m": the source phase of an import (a module of
// WebAssembly). Node 24 reads it and acorn does not, so no tree of a
// reference's is held against this file: only that Node reads it and the
// parser does. One name only, then `from`, and no clause of attributes.
// `import source from "m"` is a plain import of the name `source`. (Read since
// December 22, 2026.)

import source x from "m";
import source from from "o";
import source from "p";
import.source("q");
