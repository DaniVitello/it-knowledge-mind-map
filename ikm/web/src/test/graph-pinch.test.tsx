/** A pinch is not a tap: releasing the fingers does not change the selection. */
import { fireEvent, render } from '@testing-library/react';
import { beforeAll, describe, expect, it, vi } from 'vitest';
import GraphCanvas from '../components/GraphCanvas';

beforeAll(() => {
  const ctx: any = new Proxy({}, { get: (_t, k) => (k === 'measureText' ? () => ({ width: 10 }) : k === 'createRadialGradient' || k === 'createLinearGradient' ? () => ({ addColorStop() {} }) : () => {}), set: () => true });
  HTMLCanvasElement.prototype.getContext = (() => ctx) as any;
  HTMLCanvasElement.prototype.setPointerCapture = () => {};
  // jsdom has no PointerEvent: without pointerId the two fingers would look like one.
  class FakePointerEvent extends MouseEvent {
    pointerId: number;
    constructor(type: string, init: PointerEventInit = {}) { super(type, init); this.pointerId = init.pointerId ?? 0; }
  }
  vi.stubGlobal('PointerEvent', FakePointerEvent);
});
const nodes = [{ uid: 'c_1', title: 'TCP', slug: 'tcp', area_uid: 'networking', grado: 0, x: 0, y: 0 }];
const at = (pointerId: number, x: number, y: number) => ({ pointerId, clientX: x, clientY: y });

describe('GraphCanvas: gestures', () => {
  it('releasing a pinch neither selects nor deselects; a tap does', () => {
    const onSelect = vi.fn();
    const { container } = render(<GraphCanvas nodes={nodes} edges={[]} onSelect={onSelect} />);
    const c = container.querySelector('canvas')!;
    fireEvent.pointerDown(c, at(1, 5000, 5000));
    fireEvent.pointerDown(c, at(2, 5100, 5000));
    fireEvent.pointerMove(c, at(2, 5200, 5000));
    fireEvent.pointerUp(c, at(1, 5000, 5000));
    fireEvent.pointerUp(c, at(2, 5200, 5000));
    expect(onSelect).not.toHaveBeenCalled();
    fireEvent.pointerDown(c, at(3, 5000, 5000));
    fireEvent.pointerUp(c, at(3, 5000, 5000));
    expect(onSelect).toHaveBeenCalledTimes(1);
  });
});
