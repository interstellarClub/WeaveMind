import { Atom, Minus, Plus, RotateCcw } from "lucide-react";
import {
  MouseEvent as ReactMouseEvent,
  PointerEvent as ReactPointerEvent,
  WheelEvent,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";

import type { NodeRecord, RelationRecord } from "../types";
import { useI18n } from "../lib/i18n";

const typeColors: Record<string, string> = {
  Inspiration: "#7eb8a8",
  Idea: "#7899c9",
  Viewpoint: "#c6a66f",
  Thought: "#a18bc7",
  Reference: "#c38496",
  TopicRoot: "#c7ad67",
};

interface Props {
  nodes: NodeRecord[];
  relations: RelationRecord[];
  selectedNodeId: string | null;
  selectedNodeIds?: string[];
  onSelectNode: (nodeId: string, additive?: boolean) => void;
  onSelectNodes?: (nodeIds: string[]) => void;
  onOpenNodeMenu?: (node: NodeRecord, clientX: number, clientY: number) => void;
  connectSourceId?: string | null;
  onConnectTarget?: (nodeId: string) => void;
  selectedRelationId?: string | null;
  onSelectRelation?: (relationId: string) => void;
  onPersistNodePosition?: (node: NodeRecord, x: number, y: number) => void;
  isEvolution?: boolean;
  evolutionDuration?: number;
  evolutionPaused?: boolean;
}

interface Point {
  x: number;
  y: number;
}

const WIDTH = 1000;
const HEIGHT = 700;
const MIN_ZOOM = 0.35;
const MAX_ZOOM = 3;
const PHYSICS = {
  centerStrength: 0.0014,
  damping: 0.91,
  linkDistance: 165,
  linkStrength: 0.005,
  maxVelocity: 4.5,
  padding: 64,
  repulsion: 4_600,
};

function initialPosition(index: number, count: number): Point {
  if (index === 0) return { x: WIDTH / 2, y: HEIGHT / 2 };
  const radius = Math.min(270, 150 + count * 18);
  const angle = -Math.PI / 2 + (Math.PI * 2 * (index - 1)) / Math.max(count - 1, 1);
  return {
    x: WIDTH / 2 + Math.cos(angle) * radius,
    y: HEIGHT / 2 + Math.sin(angle) * radius,
  };
}

function naturalStarPoints(seed: string, radius: number): string {
  const seedValue = seed
    .split("")
    .reduce((total, character) => total + character.charCodeAt(0), 0);

  return Array.from({ length: 16 }, (_, index) => {
    const angle = -Math.PI / 2 + (index * Math.PI) / 8;
    const jitter =
      Math.abs(Math.sin(seedValue * 0.017 + index * 12.9898)) * 0.22;
    const isRay = index % 2 === 0;
    const isLongRay = index % 4 === 0;
    const pointRadius = isRay
      ? radius * (isLongRay ? 1.34 + jitter : 0.7 + jitter * 0.65)
      : radius * (0.2 + jitter * 0.34);
    return `${Math.cos(angle) * pointRadius},${Math.sin(angle) * pointRadius}`;
  }).join(" ");
}

function simulatePositions(
  current: Map<string, Point>,
  velocities: Map<string, Point>,
  relations: RelationRecord[],
  draggedNodeId?: string,
): Map<string, Point> {
  if (current.size === 0) return current;

  const ids = Array.from(current.keys());
  const forces = new Map<string, Point>(
    ids.map((nodeId) => [nodeId, { x: 0, y: 0 }]),
  );

  for (let leftIndex = 0; leftIndex < ids.length; leftIndex += 1) {
    for (let rightIndex = leftIndex + 1; rightIndex < ids.length; rightIndex += 1) {
      const leftId = ids[leftIndex];
      const rightId = ids[rightIndex];
      const left = current.get(leftId);
      const right = current.get(rightId);
      if (!left || !right) continue;

      const dx = right.x - left.x;
      const dy = right.y - left.y;
      const distanceSquared = Math.max(dx * dx + dy * dy, 36);
      const distance = Math.sqrt(distanceSquared);
      const force = Math.min(PHYSICS.repulsion / distanceSquared, 2.8);
      const forceX = (dx / distance) * force;
      const forceY = (dy / distance) * force;

      forces.get(leftId)!.x -= forceX;
      forces.get(leftId)!.y -= forceY;
      forces.get(rightId)!.x += forceX;
      forces.get(rightId)!.y += forceY;
    }
  }

  for (const relation of relations) {
    const source = current.get(relation.source_node_id);
    const target = current.get(relation.target_node_id);
    if (!source || !target) continue;

    const dx = target.x - source.x;
    const dy = target.y - source.y;
    const distance = Math.max(Math.sqrt(dx * dx + dy * dy), 1);
    const force = Math.max(
      -2.4,
      Math.min(2.4, (distance - PHYSICS.linkDistance) * PHYSICS.linkStrength),
    );
    const forceX = (dx / distance) * force;
    const forceY = (dy / distance) * force;

    forces.get(relation.source_node_id)!.x += forceX;
    forces.get(relation.source_node_id)!.y += forceY;
    forces.get(relation.target_node_id)!.x -= forceX;
    forces.get(relation.target_node_id)!.y -= forceY;
  }

  const next = new Map(current);
  let moving = false;

  for (const nodeId of ids) {
    const position = current.get(nodeId);
    const force = forces.get(nodeId);
    if (!position || !force) continue;
    if (nodeId === draggedNodeId) {
      velocities.set(nodeId, { x: 0, y: 0 });
      continue;
    }

    force.x += (WIDTH / 2 - position.x) * PHYSICS.centerStrength;
    force.y += (HEIGHT / 2 - position.y) * PHYSICS.centerStrength;

    const velocity = velocities.get(nodeId) ?? { x: 0, y: 0 };
    velocity.x = (velocity.x + force.x) * PHYSICS.damping;
    velocity.y = (velocity.y + force.y) * PHYSICS.damping;
    const speed = Math.hypot(velocity.x, velocity.y);
    if (speed > PHYSICS.maxVelocity) {
      velocity.x = (velocity.x / speed) * PHYSICS.maxVelocity;
      velocity.y = (velocity.y / speed) * PHYSICS.maxVelocity;
    }
    velocities.set(nodeId, velocity);

    if (Math.abs(velocity.x) < 0.003 && Math.abs(velocity.y) < 0.003) {
      velocity.x = 0;
      velocity.y = 0;
      continue;
    }

    moving = true;
    next.set(nodeId, {
      x: Math.max(
        PHYSICS.padding,
        Math.min(WIDTH - PHYSICS.padding, position.x + velocity.x),
      ),
      y: Math.max(
        PHYSICS.padding,
        Math.min(HEIGHT - PHYSICS.padding, position.y + velocity.y),
      ),
    });
  }

  return moving ? next : current;
}

export default function GraphCanvas({
  nodes,
  relations,
  selectedNodeId,
  selectedNodeIds = [],
  onSelectNode,
  onSelectNodes,
  onOpenNodeMenu,
  connectSourceId,
  onConnectTarget,
  selectedRelationId,
  onSelectRelation,
  onPersistNodePosition,
  isEvolution = false,
  evolutionDuration = 8_000,
  evolutionPaused = false,
}: Props) {
  const { t } = useI18n();
  const svgRef = useRef<SVGSVGElement>(null);
  const [positions, setPositions] = useState<Map<string, Point>>(() => new Map());
  const [viewport, setViewport] = useState({ x: 0, y: 0, scale: 1 });
  const [physicsEnabled, setPhysicsEnabled] = useState(true);
  const [selectionBox, setSelectionBox] = useState<{
    start: Point;
    end: Point;
  } | null>(null);
  const positionsRef = useRef(positions);
  const velocities = useRef(new Map<string, Point>());
  const nodeDrag = useRef<{
    node: NodeRecord;
    pointerId: number;
    previous: Point;
  } | null>(null);
  const panDrag = useRef<{
    pointerId: number;
    clientX: number;
    clientY: number;
    originX: number;
    originY: number;
  } | null>(null);
  const boxDrag = useRef<{
    pointerId: number;
    start: Point;
  } | null>(null);

  useEffect(() => {
    setPositions((current) => {
      const next = new Map<string, Point>();
      nodes.forEach((node, index) => {
        next.set(
          node.node_id,
          current.get(node.node_id) ??
            (node.layout_x !== null && node.layout_y !== null
              ? { x: node.layout_x, y: node.layout_y }
              : initialPosition(index, nodes.length)),
        );
      });
      positionsRef.current = next;
      return next;
    });
  }, [nodes]);

  useEffect(() => {
    positionsRef.current = positions;
  }, [positions]);

  useEffect(() => {
    if (!physicsEnabled) return;
    let frameId = 0;
    let lastFrameTime = 0;

    const tick = (timestamp: number) => {
      if (timestamp - lastFrameTime >= 32) {
        lastFrameTime = timestamp;
        setPositions((current) =>
          simulatePositions(
            current,
            velocities.current,
            relations,
            nodeDrag.current?.node.node_id,
          ),
        );
      }
      frameId = window.requestAnimationFrame(tick);
    };

    frameId = window.requestAnimationFrame(tick);
    return () => window.cancelAnimationFrame(frameId);
  }, [physicsEnabled, relations]);

  const pointFromEvent = (event: { clientX: number; clientY: number }): Point => {
    const svg = svgRef.current;
    if (!svg) return { x: 0, y: 0 };
    const point = svg.createSVGPoint();
    point.x = event.clientX;
    point.y = event.clientY;
    const matrix = svg.getScreenCTM();
    if (!matrix) return { x: 0, y: 0 };
    const transformed = point.matrixTransform(matrix.inverse());
    return { x: transformed.x, y: transformed.y };
  };

  const zoomAt = (factor: number, anchor: Point = { x: WIDTH / 2, y: HEIGHT / 2 }) => {
    setViewport((current) => {
      const scale = Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, current.scale * factor));
      const graphX = (anchor.x - current.x) / current.scale;
      const graphY = (anchor.y - current.y) / current.scale;
      return {
        scale,
        x: anchor.x - graphX * scale,
        y: anchor.y - graphY * scale,
      };
    });
  };

  const handleWheel = (event: WheelEvent<SVGSVGElement>) => {
    event.preventDefault();
    zoomAt(event.deltaY < 0 ? 1.12 : 0.89, pointFromEvent(event));
  };

  const startNodeDrag = (event: ReactPointerEvent<SVGGElement>, node: NodeRecord) => {
    event.stopPropagation();
    event.preventDefault();
    const position = positions.get(node.node_id);
    if (!position) return;
    (event.currentTarget as SVGGElement).setPointerCapture(event.pointerId);
    velocities.current.set(node.node_id, { x: 0, y: 0 });
    nodeDrag.current = {
      node,
      pointerId: event.pointerId,
      previous: pointFromEvent(event),
    };
  };

  const moveNode = (event: ReactPointerEvent<SVGGElement>) => {
    const drag = nodeDrag.current;
    if (!drag || drag.pointerId !== event.pointerId) return;
    const point = pointFromEvent(event);
    const delta = {
      x: (point.x - drag.previous.x) / viewport.scale,
      y: (point.y - drag.previous.y) / viewport.scale,
    };
    drag.previous = point;
    velocities.current.set(drag.node.node_id, {
      x: delta.x * 0.28,
      y: delta.y * 0.28,
    });
    setPositions((current) => {
      const position = current.get(drag.node.node_id);
      if (!position) return current;
      const next = new Map(current);
      next.set(drag.node.node_id, {
        x: position.x + delta.x,
        y: position.y + delta.y,
      });
      positionsRef.current = next;
      return next;
    });
  };

  const finishNodeDrag = (event: ReactPointerEvent<SVGGElement>) => {
    const drag = nodeDrag.current;
    if (!drag || drag.pointerId !== event.pointerId) return;
    const position = positionsRef.current.get(drag.node.node_id);
    nodeDrag.current = null;
    if (position) onPersistNodePosition?.(drag.node, position.x, position.y);
  };

  const startPan = (event: ReactPointerEvent<SVGSVGElement>) => {
    if (event.button !== 0) return;
    event.preventDefault();
    if (event.shiftKey && onSelectNodes) {
      const point = pointFromEvent(event);
      const start = {
        x: (point.x - viewport.x) / viewport.scale,
        y: (point.y - viewport.y) / viewport.scale,
      };
      boxDrag.current = { pointerId: event.pointerId, start };
      setSelectionBox({ start, end: start });
      event.currentTarget.setPointerCapture(event.pointerId);
      return;
    }
    panDrag.current = {
      pointerId: event.pointerId,
      clientX: event.clientX,
      clientY: event.clientY,
      originX: viewport.x,
      originY: viewport.y,
    };
    event.currentTarget.setPointerCapture(event.pointerId);
  };

  const movePan = (event: ReactPointerEvent<SVGSVGElement>) => {
    if (boxDrag.current?.pointerId === event.pointerId) {
      const point = pointFromEvent(event);
      setSelectionBox({
        start: boxDrag.current.start,
        end: {
          x: (point.x - viewport.x) / viewport.scale,
          y: (point.y - viewport.y) / viewport.scale,
        },
      });
      return;
    }
    const drag = panDrag.current;
    if (!drag || drag.pointerId !== event.pointerId) return;
    setViewport((current) => ({
      ...current,
      x: drag.originX + event.clientX - drag.clientX,
      y: drag.originY + event.clientY - drag.clientY,
    }));
  };

  const finishPan = (event: ReactPointerEvent<SVGSVGElement>) => {
    if (boxDrag.current?.pointerId === event.pointerId && selectionBox) {
      const left = Math.min(selectionBox.start.x, selectionBox.end.x);
      const right = Math.max(selectionBox.start.x, selectionBox.end.x);
      const top = Math.min(selectionBox.start.y, selectionBox.end.y);
      const bottom = Math.max(selectionBox.start.y, selectionBox.end.y);
      const selected = nodes
        .filter((node) => {
          const position = positions.get(node.node_id);
          return (
            position &&
            position.x >= left &&
            position.x <= right &&
            position.y >= top &&
            position.y <= bottom
          );
        })
        .map((node) => node.node_id);
      onSelectNodes?.(selected);
      boxDrag.current = null;
      setSelectionBox(null);
      return;
    }
    if (panDrag.current?.pointerId === event.pointerId) panDrag.current = null;
  };

  const focusNode = (node: NodeRecord) => {
    const position = positions.get(node.node_id);
    if (!position) return;
    setViewport((current) => ({
      scale: 1.45,
      x: WIDTH / 2 - position.x * 1.45,
      y: HEIGHT / 2 - position.y * 1.45,
    }));
  };

  const relationElements = useMemo(
    () =>
      relations.map((relation) => {
        const source = positions.get(relation.source_node_id);
        const target = positions.get(relation.target_node_id);
        return { relation, source, target };
      }),
    [relations, positions],
  );
  const evolutionMoments = useMemo(() => {
    const timestamps = [
      ...nodes.map((node) => new Date(node.created_at).getTime()),
      ...relations.map((relation) => new Date(relation.created_at).getTime()),
    ].filter(Number.isFinite);
    return Array.from(new Set(timestamps)).sort((left, right) => left - right);
  }, [nodes, relations]);
  const appearanceDelay = (createdAt: string) => {
    if (evolutionMoments.length <= 1) return 0;
    const timestamp = new Date(createdAt).getTime();
    const index = evolutionMoments.indexOf(timestamp);
    const window = Math.max(evolutionDuration - 900, 1);
    return Math.round((Math.max(index, 0) / (evolutionMoments.length - 1)) * window);
  };

  return (
    <div
      className={
        isEvolution
          ? evolutionPaused
            ? "graph-canvas graph-svg-canvas is-evolution evolution-paused"
            : "graph-canvas graph-svg-canvas is-evolution"
          : "graph-canvas graph-svg-canvas"
      }
    >
      <svg
        aria-label={t("知识图谱画布")}
        onPointerDown={startPan}
        onPointerMove={movePan}
        onPointerUp={finishPan}
        onPointerCancel={finishPan}
        onWheel={handleWheel}
        preserveAspectRatio="xMidYMid meet"
        ref={svgRef}
        role="img"
        viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
      >
        <g transform={`translate(${viewport.x} ${viewport.y}) scale(${viewport.scale})`}>
          <g className="graph-svg-relations">
            {relationElements.map(({ relation, source, target }) => {
              if (!source || !target) return null;
              return (
                <g
                  className={
                    relation.relation_id === selectedRelationId
                      ? "graph-svg-relation selected"
                      : "graph-svg-relation"
                  }
                  key={relation.relation_id}
                  onClick={(event) => {
                    event.stopPropagation();
                    onSelectRelation?.(relation.relation_id);
                  }}
                  style={{
                    animationDelay: `${appearanceDelay(relation.created_at)}ms`,
                    cursor: "pointer",
                  }}
                >
                  <line className="graph-svg-edge-hit" x1={source.x} x2={target.x} y1={source.y} y2={target.y} />
                  <line
                    className={`graph-svg-edge ${relation.status}`}
                    pathLength={1}
                    x1={source.x}
                    x2={target.x}
                    y1={source.y}
                    y2={target.y}
                  />
                  <text
                    className="graph-svg-edge-label"
                    x={(source.x + target.x) / 2}
                    y={(source.y + target.y) / 2 - 7}
                  >
                    {relation.relation_type}
                  </text>
                </g>
              );
            })}
          </g>
          <g>
            {nodes.map((node) => {
              const position = positions.get(node.node_id);
              if (!position) return null;
              const selected =
                node.node_id === selectedNodeId ||
                selectedNodeIds.includes(node.node_id) ||
                node.node_id === connectSourceId;
              const color = typeColors[node.type] ?? "#9bb7ff";
              const radius = node.type === "TopicRoot" ? 21 : 16;
              const gradientId = `star-${node.node_id.replace(/[^a-zA-Z0-9_-]/g, "")}`;
              const phase =
                node.node_id.split("").reduce((total, character) => {
                  return total + character.charCodeAt(0);
                }, 0) % 24;
              return (
                <g
                  className={selected ? "graph-svg-node selected" : "graph-svg-node"}
                  key={node.node_id}
                  onClick={(event) => {
                    event.stopPropagation();
                    if (connectSourceId && connectSourceId !== node.node_id) {
                      onConnectTarget?.(node.node_id);
                      return;
                    }
                    onSelectNode(node.node_id, event.shiftKey);
                  }}
                  onContextMenu={(event: ReactMouseEvent) => {
                    event.preventDefault();
                    event.stopPropagation();
                    setSelectionBox(null);
                    onOpenNodeMenu?.(node, event.clientX, event.clientY);
                  }}
                  onDoubleClick={(event) => {
                    event.stopPropagation();
                    focusNode(node);
                  }}
                  onPointerCancel={finishNodeDrag}
                  onPointerDown={(event) => startNodeDrag(event, node)}
                  onPointerMove={moveNode}
                  onPointerUp={finishNodeDrag}
                  role="button"
                  style={{
                    animationDelay: `${appearanceDelay(node.created_at)}ms`,
                    color,
                    cursor: "grab",
                  }}
                  tabIndex={0}
                  transform={`translate(${position.x} ${position.y})`}
                >
                  {selected && <circle className="graph-star-selection" r={radius + 21} />}
                  <defs>
                    <radialGradient cx="38%" cy="34%" id={`${gradientId}-core`} r="68%">
                      <stop offset="0%" stopColor="#ffffff" />
                      <stop offset="20%" stopColor={color} stopOpacity="1" />
                      <stop offset="58%" stopColor={color} stopOpacity="0.72" />
                      <stop offset="100%" stopColor={color} stopOpacity="0" />
                    </radialGradient>
                    <radialGradient cx="50%" cy="50%" id={`${gradientId}-corona`} r="50%">
                      <stop offset="0%" stopColor={color} stopOpacity="0.38" />
                      <stop offset="42%" stopColor={color} stopOpacity="0.14" />
                      <stop offset="100%" stopColor={color} stopOpacity="0" />
                    </radialGradient>
                  </defs>
                  <circle
                    className="graph-star-corona"
                    fill={`url(#${gradientId}-corona)`}
                    r={radius * 4.2}
                  />
                  <polygon
                    className="graph-star-rays"
                    fill={color}
                    points={naturalStarPoints(
                      node.node_id,
                      selected ? radius + 4 : radius,
                    )}
                    style={{ animationDelay: `-${phase}${Math.floor(phase / 3) % 2 ? ".4" : ".7"}s` }}
                  />
                  <circle
                    className="graph-star-core"
                    fill={`url(#${gradientId}-core)`}
                    r={radius * 1.14}
                  />
                  <ellipse
                    className="graph-star-ring"
                    rx={radius * 1.45}
                    ry={radius * 0.42}
                    transform="rotate(-28)"
                  />
                  <circle className="graph-star-center" r={radius * 0.2} />
                  <text className="graph-svg-node-label" y={radius + (selected ? 25 : 22)}>
                    {node.title.length > 28 ? `${node.title.slice(0, 28)}…` : node.title}
                  </text>
                </g>
              );
            })}
          </g>
          {selectionBox && (
            <rect
              className="graph-selection-box"
              fill="rgba(123, 188, 214, 0.16)"
              height={Math.abs(selectionBox.end.y - selectionBox.start.y)}
              stroke="rgba(166, 226, 243, 0.85)"
              strokeDasharray="6 4"
              width={Math.abs(selectionBox.end.x - selectionBox.start.x)}
              x={Math.min(selectionBox.start.x, selectionBox.end.x)}
              y={Math.min(selectionBox.start.y, selectionBox.end.y)}
            />
          )}
        </g>
      </svg>
      <div className="graph-zoom-controls">
        <button
          aria-pressed={physicsEnabled}
          className={physicsEnabled ? "physics-active" : ""}
          onClick={() => setPhysicsEnabled((enabled) => !enabled)}
          title={physicsEnabled ? t("暂停物理引擎") : t("启动物理引擎")}
          type="button"
        >
          <Atom size={15} />
        </button>
        <button onClick={() => zoomAt(1.2)} title={t("放大")} type="button"><Plus size={15} /></button>
        <button onClick={() => zoomAt(0.83)} title={t("缩小")} type="button"><Minus size={15} /></button>
        <button onClick={() => setViewport({ x: 0, y: 0, scale: 1 })} title={t("重置视图")} type="button"><RotateCcw size={14} /></button>
        <span>{Math.round(viewport.scale * 100)}%</span>
      </div>
    </div>
  );
}
