import {
  PointerEvent as ReactPointerEvent,
  useRef,
  useState,
  type CSSProperties,
} from "react";

interface DragState {
  offsetX: number;
  offsetY: number;
  pageLeft: number;
  pageTop: number;
  panelHeight: number;
  panelWidth: number;
  pointerId: number;
  viewportHeight: number;
  viewportWidth: number;
}

export default function useDraggablePanel(initialPosition?: { x: number; y: number }) {
  const [position, setPosition] = useState(initialPosition ?? null);
  const drag = useRef<DragState | null>(null);

  const onPointerDown = (event: ReactPointerEvent<HTMLElement>) => {
    if (event.button !== 0) return;
    const panel = event.currentTarget.closest<HTMLElement>("[data-floating-panel]");
    const page = panel?.closest<HTMLElement>(".unified-graph-page");
    if (!panel || !page) return;

    event.preventDefault();
    event.stopPropagation();
    event.currentTarget.setPointerCapture(event.pointerId);

    const panelRect = panel.getBoundingClientRect();
    const pageRect = page.getBoundingClientRect();
    setPosition({
      x: panelRect.left - pageRect.left,
      y: panelRect.top - pageRect.top,
    });
    drag.current = {
      offsetX: event.clientX - panelRect.left,
      offsetY: event.clientY - panelRect.top,
      pageLeft: pageRect.left,
      pageTop: pageRect.top,
      panelHeight: panelRect.height,
      panelWidth: panelRect.width,
      pointerId: event.pointerId,
      viewportHeight: pageRect.height,
      viewportWidth: pageRect.width,
    };
  };

  const onPointerMove = (event: ReactPointerEvent<HTMLElement>) => {
    const activeDrag = drag.current;
    if (!activeDrag || activeDrag.pointerId !== event.pointerId) return;

    const margin = 10;
    const minY = 58;
    setPosition({
      x: Math.max(
        margin,
        Math.min(
          activeDrag.viewportWidth - activeDrag.panelWidth - margin,
          event.clientX - activeDrag.pageLeft - activeDrag.offsetX,
        ),
      ),
      y: Math.max(
        minY,
        Math.min(
          activeDrag.viewportHeight - activeDrag.panelHeight - margin,
          event.clientY - activeDrag.pageTop - activeDrag.offsetY,
        ),
      ),
    });
  };

  const finishDrag = (event: ReactPointerEvent<HTMLElement>) => {
    if (drag.current?.pointerId === event.pointerId) drag.current = null;
  };

  const style: CSSProperties | undefined = position
    ? {
        left: position.x,
        top: position.y,
        right: "auto",
        bottom: "auto",
        transform: "none",
      }
    : undefined;

  return {
    dragHandleProps: {
      onPointerCancel: finishDrag,
      onPointerDown,
      onPointerMove,
      onPointerUp: finishDrag,
    },
    style,
  };
}
