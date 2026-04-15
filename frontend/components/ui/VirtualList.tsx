'use client';

import {
  type ReactNode,
  useCallback,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
} from 'react';

type VirtualListProps<T> = {
  items: T[];
  getKey: (item: T, index: number) => string | number;
  renderItem: (item: T, index: number) => ReactNode;
  estimateItemHeight: number;
  overscan?: number;
  gap?: number;
  className?: string;
  emptyState?: ReactNode;
};

type VirtualRowProps = {
  top: number;
  onHeightChange: (height: number) => void;
  children: ReactNode;
};

function VirtualRow({ top, onHeightChange, children }: VirtualRowProps) {
  const ref = useRef<HTMLDivElement | null>(null);

  useLayoutEffect(() => {
    const element = ref.current;
    if (!element) {
      return;
    }

    const updateHeight = () => {
      onHeightChange(element.getBoundingClientRect().height);
    };

    updateHeight();

    if (typeof ResizeObserver === 'undefined') {
      return;
    }

    const observer = new ResizeObserver(() => updateHeight());
    observer.observe(element);
    return () => observer.disconnect();
  }, [onHeightChange]);

  return (
    <div
      ref={ref}
      style={{
        position: 'absolute',
        top,
        left: 0,
        right: 0,
      }}
    >
      {children}
    </div>
  );
}

export default function VirtualList<T>({
  items,
  getKey,
  renderItem,
  estimateItemHeight,
  overscan = 4,
  gap = 0,
  className,
  emptyState,
}: VirtualListProps<T>) {
  const scrollRef = useRef<HTMLDivElement | null>(null);
  const [scrollTop, setScrollTop] = useState(0);
  const [viewportHeight, setViewportHeight] = useState(0);
  const [measureVersion, setMeasureVersion] = useState(0);
  const measuredHeightsRef = useRef(new Map<string | number, number>());

  useLayoutEffect(() => {
    const element = scrollRef.current;
    if (!element) {
      return;
    }

    const updateViewportHeight = () => {
      setViewportHeight(element.clientHeight);
    };

    updateViewportHeight();

    if (typeof ResizeObserver === 'undefined') {
      return;
    }

    const observer = new ResizeObserver(() => updateViewportHeight());
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  const itemMetrics = useMemo(() => {
    let offset = 0;

    return items.map((item, index) => {
      const key = getKey(item, index);
      const measuredHeight = measuredHeightsRef.current.get(key) ?? estimateItemHeight;
      const metric = {
        key,
        index,
        top: offset,
        height: measuredHeight,
      };

      offset += measuredHeight + (index < items.length - 1 ? gap : 0);
      return metric;
    });
  }, [estimateItemHeight, gap, getKey, items, measureVersion]);

  const totalHeight = itemMetrics.length
    ? itemMetrics[itemMetrics.length - 1].top + itemMetrics[itemMetrics.length - 1].height
    : 0;

  const visibleRange = useMemo(() => {
    if (!itemMetrics.length) {
      return { start: 0, end: 0 };
    }

    if (viewportHeight <= 0) {
      return { start: 0, end: Math.min(itemMetrics.length, overscan * 2 + 8) };
    }

    const viewportBottom = scrollTop + viewportHeight;
    let start = 0;
    while (
      start < itemMetrics.length &&
      itemMetrics[start].top + itemMetrics[start].height < scrollTop
    ) {
      start += 1;
    }

    let end = start;
    while (end < itemMetrics.length && itemMetrics[end].top < viewportBottom) {
      end += 1;
    }

    return {
      start: Math.max(0, start - overscan),
      end: Math.min(itemMetrics.length, end + overscan),
    };
  }, [itemMetrics, overscan, scrollTop, viewportHeight]);

  const visibleItems = itemMetrics.slice(visibleRange.start, visibleRange.end);

  const handleHeightChange = useCallback((key: string | number, height: number) => {
    const nextHeight = Math.ceil(height);
    const currentHeight = measuredHeightsRef.current.get(key);
    if (!nextHeight || currentHeight === nextHeight) {
      return;
    }

    measuredHeightsRef.current.set(key, nextHeight);
    setMeasureVersion((current) => current + 1);
  }, []);

  if (!items.length) {
    return <div className={className}>{emptyState}</div>;
  }

  return (
    <div
      ref={scrollRef}
      className={className}
      onScroll={(event) => setScrollTop(event.currentTarget.scrollTop)}
    >
      <div style={{ position: 'relative', height: totalHeight }}>
        {visibleItems.map((metric) => (
          <VirtualRow
            key={metric.key}
            top={metric.top}
            onHeightChange={(height) => handleHeightChange(metric.key, height)}
          >
            {renderItem(items[metric.index], metric.index)}
          </VirtualRow>
        ))}
      </div>
    </div>
  );
}
