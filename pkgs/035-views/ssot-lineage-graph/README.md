# @ssot-registry/lineage-graph

<p align="center"><a href="https://github.com/groupsum/ssot-registry"><img src="https://raw.githubusercontent.com/groupsum/ssot-registry/master/docs/assets/project-logo.svg" alt="SSOT Registry — linked requirements, tests and evidence" width="300"></a></p>

## Overview

Render an SSOT lineage payload in a React application or export an offline HTML viewer. The workspace shell supports graph navigation, layout selection and node inspection.

## Getting started

Install the [npm package](https://www.npmjs.com/package/@ssot-registry/lineage-graph) with React and React DOM 18 or later.

```sh
pnpm add @ssot-registry/lineage-graph react react-dom
```

## Usage

```tsx
import { LineageGraphApp, type LineagePayload } from "@ssot-registry/lineage-graph";

export function Viewer({ payload }: { payload: LineagePayload }) {
  return <LineageGraphApp payload={payload} />;
}
```

`LineageGraphApp` is the forward path for new integrations. The lower-level `LineageGraph` canvas export remains available for compatibility. Use `createStandaloneHtml(payload)` to generate a portable document.

## Package boundary

The [source package](https://github.com/groupsum/ssot-registry/tree/master/pkgs/035-views/ssot-lineage-graph) owns rendering and interaction. The Python runtime owns the payload and bundles the standalone JavaScript and CSS for offline use.

## Verification and governance

With Node 24 and pnpm 10.28.0, run `pnpm install --frozen-lockfile` and `pnpm test` at the repository root. Run `pnpm build` after changing the viewer and commit the updated assets with the source. The [package index](https://github.com/groupsum/ssot-registry/blob/master/index.toml) records ownership and layer membership.

## License and attribution

[Apache License 2.0](LICENSE)
