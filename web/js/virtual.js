// A small windowing list: only the items in (and just around) the viewport
// exist in the DOM, so 14,693 rows cost the same as 30.
//
// Layout is a CSS grid-like placement: `columns` items per row, each
// `itemHeight` tall; items are absolutely positioned inside a spacer whose
// height is the full list height.

const OVERSCAN_ROWS = 4;

export class VirtualList {
  /**
   * @param {HTMLElement} scroller  element with overflow:auto and a fixed height
   * @param {HTMLElement} spacer    first child of scroller, position:relative
   * @param {(index: number) => HTMLElement} renderItem
   */
  constructor(scroller, spacer, renderItem) {
    this.scroller = scroller;
    this.spacer = spacer;
    this.renderItem = renderItem;
    this.count = 0;
    this.itemHeight = 40;
    this.columns = 1;
    this.mounted = new Map();
    this.raf = 0;
    scroller.addEventListener("scroll", () => this.schedule(), { passive: true });
    new ResizeObserver(() => this.schedule()).observe(scroller);
  }

  setLayout({ count = this.count, itemHeight = this.itemHeight, columns = this.columns }) {
    this.count = count;
    this.itemHeight = itemHeight;
    this.columns = columns;
    this.spacer.style.height = `${Math.ceil(count / columns) * itemHeight}px`;
    this.reset();
  }

  /** Drop every mounted item and draw the window again. */
  reset() {
    for (const el of this.mounted.values()) el.remove();
    this.mounted.clear();
    this.render();
  }

  schedule() {
    if (this.raf) return;
    this.raf = requestAnimationFrame(() => {
      this.raf = 0;
      this.render();
    });
  }

  range() {
    const rowH = this.itemHeight;
    const top = this.scroller.scrollTop;
    const first = Math.max(0, Math.floor(top / rowH) - OVERSCAN_ROWS);
    const last = Math.ceil((top + this.scroller.clientHeight) / rowH) + OVERSCAN_ROWS;
    return [first * this.columns, Math.min(this.count, last * this.columns)];
  }

  render() {
    const [from, to] = this.range();
    for (const [index, el] of this.mounted) {
      if (index < from || index >= to) {
        el.remove();
        this.mounted.delete(index);
      }
    }
    const width = this.spacer.clientWidth / this.columns;
    const frag = document.createDocumentFragment();
    for (let i = from; i < to; i++) {
      if (this.mounted.has(i)) continue;
      const el = this.renderItem(i);
      const row = Math.floor(i / this.columns);
      const col = i % this.columns;
      el.style.position = "absolute";
      el.style.top = `${row * this.itemHeight}px`;
      el.style.height = `${this.itemHeight}px`;
      el.style.left = `${col * width}px`;
      el.style.width = `${width}px`;
      this.mounted.set(i, el);
      frag.append(el);
    }
    this.spacer.append(frag);
  }

  /** Scroll the minimum needed to make item `index` fully visible. */
  reveal(index) {
    const row = Math.floor(index / this.columns);
    const top = row * this.itemHeight;
    const view = this.scroller.clientHeight;
    if (top < this.scroller.scrollTop) this.scroller.scrollTop = top;
    else if (top + this.itemHeight > this.scroller.scrollTop + view) this.scroller.scrollTop = top + this.itemHeight - view;
    this.render();
  }

  scrollToTop() {
    this.scroller.scrollTop = 0;
  }
}
