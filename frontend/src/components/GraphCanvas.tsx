import cytoscape, { Core, ElementDefinition } from "cytoscape";
import { useEffect, useRef } from "react";

import type { NodeRecord, RelationRecord } from "../types";

const typeColors: Record<string, string> = {
  Inspiration: "#60d7c0",
  Idea: "#6ea8ff",
  Viewpoint: "#f1b768",
  Thought: "#b692ff",
  Reference: "#f0789a",
  TopicRoot: "#f6c85f",
};

interface Props {
  nodes: NodeRecord[];
  relations: RelationRecord[];
  selectedNodeId: string | null;
  onSelectNode: (nodeId: string) => void;
}

export default function GraphCanvas({
  nodes,
  relations,
  selectedNodeId,
  onSelectNode,
}: Props) {
  const container = useRef<HTMLDivElement>(null);
  const graph = useRef<Core | null>(null);

  useEffect(() => {
    if (!container.current) return;
    const instance = cytoscape({
      container: container.current,
      elements: [],
      style: [
        {
          selector: "node",
          style: {
            "background-color": "data(color)",
            "border-color": "#0b1120",
            "border-width": 4,
            color: "#eaf0ff",
            label: "data(label)",
            "font-size": 12,
            "text-wrap": "wrap",
            "text-max-width": "140px",
            "text-valign": "bottom",
            "text-margin-y": 10,
            width: 34,
            height: 34,
            "overlay-opacity": 0,
          },
        },
        {
          selector: 'node[status = "staged"], node[status = "quarantined"]',
          style: {
            "border-style": "dashed",
            "border-color": "#f1b768",
            "border-width": 3,
          },
        },
        {
          selector: "node:selected",
          style: {
            "border-color": "#ffffff",
            "border-width": 4,
            width: 45,
            height: 45,
          },
        },
        {
          selector: "edge",
          style: {
            width: 1.5,
            "line-color": "#34476a",
            "target-arrow-color": "#34476a",
            "target-arrow-shape": "triangle",
            "curve-style": "bezier",
            label: "data(label)",
            color: "#8191b1",
            "font-size": 9,
            "text-background-color": "#0b1120",
            "text-background-opacity": 0.85,
            "text-background-padding": "3px",
          },
        },
        {
          selector: 'edge[status = "staged"], edge[status = "quarantined"]',
          style: {
            "line-style": "dashed",
            "line-color": "#e6a551",
            "target-arrow-color": "#e6a551",
          },
        },
        {
          selector: 'edge[status = "promoted"]',
          style: {
            "line-color": "#4fc9ad",
            "target-arrow-color": "#4fc9ad",
          },
        },
      ],
      layout: { name: "preset" },
      minZoom: 0.15,
      maxZoom: 1.55,
    });
    instance.on("tap", "node", (event) => onSelectNode(event.target.id()));
    graph.current = instance;
    return () => {
      instance.destroy();
      graph.current = null;
    };
  }, [onSelectNode]);

  useEffect(() => {
    const instance = graph.current;
    if (!instance) return;
    const elements: ElementDefinition[] = [
      ...nodes.map((node) => ({
        data: {
          id: node.node_id,
          label: node.title,
          color: typeColors[node.type] ?? "#8da8d8",
          status: node.status,
        },
        position:
          node.layout_x !== null && node.layout_y !== null
            ? { x: node.layout_x, y: node.layout_y }
            : undefined,
      })),
      ...relations.map((relation) => ({
        data: {
          id: relation.relation_id,
          source: relation.source_node_id,
          target: relation.target_node_id,
          label: relation.relation_type,
          status: relation.status,
        },
      })),
    ];
    instance.elements().remove();
    instance.add(elements);
    instance
      .layout({
        name: "breadthfirst",
        animate: false,
        fit: true,
        padding: 70,
        directed: true,
        spacingFactor: 1.25,
      })
      .run();
    if (selectedNodeId) {
      instance.getElementById(selectedNodeId).select();
    }
  }, [nodes, relations, selectedNodeId]);

  return <div className="graph-canvas" ref={container} />;
}

