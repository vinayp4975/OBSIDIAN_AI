import {
  Background,
  Controls,
  MarkerType,
  ReactFlow,
  type Edge,
  type Node,
} from '@xyflow/react';
import '@xyflow/react/dist/style.css';
import { useMemo, useState } from 'react';
import type { BlastRadiusData, BlastRadiusNode } from '../../services/investigationService';
import { StatusBadge } from '../ui/StatusBadge';

interface BlastRadiusGraphProps {
  data: BlastRadiusData | null;
}

function styleForNode(node: BlastRadiusNode): {
  border: string;
  bg: string;
  badge: string;
  dashed: boolean;
} {
  if (node.impact_role === 'origin') {
    return { border: '#EF4444', bg: '#FEF2F2', badge: 'Origin', dashed: false };
  }
  if (node.observed_affected) {
    return { border: '#F59E0B', bg: '#FFFBEB', badge: 'Observed Affected', dashed: false };
  }
  if (node.health_status === 'healthy') {
    return { border: '#16A34A', bg: '#F0FDF4', badge: 'Healthy (At Risk)', dashed: true };
  }
  if (node.health_status === 'unknown') {
    return { border: '#94A3B8', bg: '#F8FAFC', badge: 'Unknown', dashed: true };
  }
  return { border: '#7C3AED', bg: '#F0E9FF', badge: 'Potentially Affected', dashed: true };
}

export function BlastRadiusGraph({ data }: BlastRadiusGraphProps) {
  const [selected, setSelected] = useState<BlastRadiusNode | null>(null);

  const { nodes, edges } = useMemo(() => {
    if (!data || data.nodes.length === 0) {
      return { nodes: [] as Node[], edges: [] as Edge[] };
    }
    const byHop = new Map<number, BlastRadiusNode[]>();
    for (const n of data.nodes) {
      const list = byHop.get(n.hop) ?? [];
      list.push(n);
      byHop.set(n.hop, list);
    }

    const flowNodes: Node[] = [];
    for (const [hop, group] of Array.from(byHop.entries()).sort((a, b) => a[0] - b[0])) {
      group.forEach((n, idx) => {
        const st = styleForNode(n);
        flowNodes.push({
          id: n.id,
          position: { x: hop * 240 + 20, y: idx * 105 + 20 },
          data: {
            label: (
              <div className="text-left">
                <div className="text-[10px] font-semibold uppercase tracking-wide text-[#64748B]">
                  {st.badge} · Hop {n.hop}
                </div>
                <div className="truncate text-xs font-semibold text-[#111827]">{n.name}</div>
                <div className="text-[10px] text-[#64748B]">
                  {n.service_type} · {n.health_status}
                </div>
              </div>
            ),
          },
          style: {
            width: 195,
            borderRadius: 14,
            border: `2px ${st.dashed ? 'dashed' : 'solid'} ${st.border}`,
            backgroundColor: st.bg,
            padding: '8px 10px',
          },
        });
      });
    }

    const flowEdges: Edge[] = data.edges.map((e) => ({
      id: e.id,
      source: e.source,
      target: e.target,
      label: e.dependency_type,
      animated: true,
      style: { stroke: '#7C3AED', strokeDasharray: '5 3' },
      markerEnd: { type: MarkerType.ArrowClosed, color: '#7C3AED' },
    }));

    return { nodes: flowNodes, edges: flowEdges };
  }, [data]);

  if (!data || data.nodes.length === 0) {
    return (
      <div className="rounded-xl border border-dashed border-[#E5E7EB] p-6 text-center text-xs text-[#64748B]">
        No service dependency topology recorded for this incident.
      </div>
    );
  }

  const sum = data.summary;

  return (
    <div className="space-y-3">
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-5 text-xs">
        <div className="rounded-xl border border-[#E5E7EB] bg-[#F7F7FB] p-2.5">
          <div className="text-[11px] text-[#64748B]">Direct Dependents</div>
          <div className="mt-0.5 text-base font-bold text-[#111827]">{sum.direct_dependents}</div>
        </div>
        <div className="rounded-xl border border-[#E5E7EB] bg-[#F7F7FB] p-2.5">
          <div className="text-[11px] text-[#64748B]">Indirect Dependents</div>
          <div className="mt-0.5 text-base font-bold text-[#111827]">{sum.indirect_dependents}</div>
        </div>
        <div className="rounded-xl border border-[#E5E7EB] bg-[#FFFBEB] p-2.5">
          <div className="text-[11px] text-[#B45309]">Observed Affected</div>
          <div className="mt-0.5 text-base font-bold text-[#B45309]">{sum.observed_affected}</div>
        </div>
        <div className="rounded-xl border border-[#E5E7EB] bg-[#F0E9FF] p-2.5">
          <div className="text-[11px] text-[#7C3AED]">Potentially Affected</div>
          <div className="mt-0.5 text-base font-bold text-[#7C3AED]">{sum.potentially_affected}</div>
        </div>
        <div className="rounded-xl border border-[#E5E7EB] bg-[#F8FAFC] p-2.5">
          <div className="text-[11px] text-[#64748B]">Unknown Impact</div>
          <div className="mt-0.5 text-base font-bold text-[#475569]">{sum.unknown_impact}</div>
        </div>
      </div>

      <div className="h-72 w-full overflow-hidden rounded-2xl border border-[#E5E7EB] bg-[#FFFFFF]">
        <ReactFlow
          nodes={nodes}
          edges={edges}
          fitView
          onNodeClick={(_, node) => {
            const found = data.nodes.find((n) => n.id === node.id) ?? null;
            setSelected(found);
          }}
        >
          <Background color="#E5E7EB" gap={18} />
          <Controls showInteractive={false} />
        </ReactFlow>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-[#64748B]">
        <div className="flex flex-wrap items-center gap-3">
          <span className="inline-flex items-center gap-1">
            <span className="h-2.5 w-2.5 rounded-full bg-[#EF4444]" /> Origin
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="h-2.5 w-2.5 rounded-full bg-[#F59E0B]" /> Observed Affected
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="h-2.5 w-2.5 rounded-full border border-dashed border-[#7C3AED] bg-[#F0E9FF]" /> Potentially Affected
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="h-2.5 w-2.5 rounded-full bg-[#16A34A]" /> Healthy
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="h-2.5 w-2.5 rounded-full bg-[#94A3B8]" /> Unknown
          </span>
        </div>
        {selected ? (
          <div className="flex items-center gap-2 text-[#111827]">
            <span className="font-semibold">{selected.name}</span>
            <StatusBadge tone="neutral" label={selected.health_status} />
          </div>
        ) : null}
      </div>
    </div>
  );
}
