# Graph Rendering Decision

## Status

Accepted for v1.2 local deployment.

## Context

The design baseline recommends Cytoscape.js. WeaveMind's graph has two visual
requirements that are stronger than those of an ordinary node-link editor:

- nodes must remain readable as natural star objects with stable custom
  gradients, coronas and labels;
- nodes and edges must participate in the same continuous physics simulation,
  drag, pan, zoom and evolution replay.

## Decision

The primary graph canvas uses an SVG renderer implemented in
`frontend/src/components/GraphCanvas.tsx`. It provides the capabilities that
were required from the Cytoscape baseline:

- pan, wheel zoom, drag, double-click focus and persisted node positions;
- multi-selection through Shift-click and drag box selection;
- node context menu, canvas relation creation, selected-edge editing and
  relation-direction reversal;
- deterministic force simulation and edge-following movement;
- event-history evolution replay with all nodes and relations present in each
  persisted frame.

## Boundary

This is an explicit equivalent-technology decision, not an assertion that the
Cytoscape package is currently used. If graph volume exceeds the measured
local target, the rendering layer can be replaced without changing the graph
API contract. Any replacement must preserve the interaction and visual
acceptance tests listed above.
