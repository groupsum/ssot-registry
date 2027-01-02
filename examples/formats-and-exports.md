# Formats and exports example

This example shows how to render CLI responses in alternate formats and export durable artifacts for registry and graph data.

## 1) Render list commands in multiple formats

```bash
# YAML output to stdout
ssot-registry --output-format yaml feature list .

# CSV output to stdout
ssot-registry --output-format csv claim list .

# Table/DF-style output
ssot-registry --output-format df test list .

# Save rendered output to a file
ssot-registry --output-format csv --output-file .ssot/exports/features.csv feature list .
```

## 2) Export full registry document

```bash
# Export canonical data in different derived formats
ssot-registry registry export . --format json --output .ssot/exports/registry.json
ssot-registry registry export . --format yaml --output .ssot/exports/registry.yaml
ssot-registry registry export . --format toml --output .ssot/exports/registry.toml
```

## 3) Export graph as machine-readable, source, and images

```bash
# Graph as JSON
ssot-registry graph export . --format json --output .ssot/graphs/registry.graph.json

# Graphviz source (DOT)
ssot-registry graph export . --format dot --output .ssot/graphs/registry.graph.dot

# Rendered images (requires `dot` from Graphviz in PATH)
ssot-registry graph export . --format png --output .ssot/graphs/registry.graph.png
ssot-registry graph export . --format svg --output .ssot/graphs/registry.graph.svg
```

## 4) Explore a lineage graph offline

After [setting up the workspace](../README.md#development-setup), run this
from the repository root with the bundled [advanced example](advanced-repo/).

```sh
uv run --locked ssot graph lineage examples/advanced-repo --output .tmp/advanced-lineage.html
```

The command reports 6 nodes and 8 edges. The HTML file contains both the
viewer and the example data. You can copy just that file to another
directory or computer.

1. Disconnect from the network and open `.tmp/advanced-lineage.html` using
   your browser's **Open File** command. No web server is needed.
2. In **Registry Index**, select the **RFC 9000 connection migration**
   feature (`feat:rfc.9000.connection-migration`).
3. In the details panel under **Downstream Relations**, select the test
   linked by `covered_by`. The panel switches to **Connection migration
   regression suite** and shows `tests/test_connection_migration.py`.

## 5) Validate generated artifacts

```bash
# quick checks
ls .ssot/exports
ls .ssot/graphs
```
