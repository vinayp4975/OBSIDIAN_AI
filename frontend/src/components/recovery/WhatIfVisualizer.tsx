import '@xyflow/react/dist/style.css';
import { Background, Edge, Node, ReactFlow } from '@xyflow/react';
import { AlertTriangle, CheckCircle2, Info, ShieldAlert } from 'lucide-react';
import type { WhatIfGraphNode, WhatIfSimulationResult } from '../../services/recoveryService';

function nodeStyleForState(node: WhatIfGraphNode, isPredicted: boolean) {
  let background = '#F8FAFC';
  let border = '1.5px solid #94A3B8';
  let color = '#1E293B';

  if (node.visual_state === 'green_observed_healthy') {
    background = '#ECFDF5';
    border = '1.5px solid #10B981';
    color = '#065F46';
  } else if (node.visual_state === 'red_observed_unavailable') {
    background = '#FEF2F2';
    border = '1.5px solid #EF4444';
    color = '#991B1B';
  } else if (node.visual_state === 'amber_observed_degraded') {
    background = '#FFFBEB';
    border = '1.5px solid #F59E0B';
    color = '#92400E';
  }

  if (isPredicted && node.purple_outline) {
    border = '2.5px solid #7C3AED';
  }

  return {
    background,
    border,
    color,
    borderRadius: '12px',
    padding: '8px 10px',
    fontSize: '11px',
    width: 165,
  };
}

function buildFlow(
  nodesData: WhatIfGraphNode[],
  edgesData: Array<{ id: string; source: string; target: string; dependency_type: string }>,
  isPredicted: boolean,
): { nodes: Node[]; edges: Edge[] } {
  const byHop = new Map<number, WhatIfGraphNode[]>();
  for (const n of nodesData) {
    const arr = byHop.get(n.hop) ?? [];
    arr.push(n);
    byHop.set(n.hop, arr);
  }

  const nodes: Node[] = [];
  for (const n of nodesData) {
    const siblings = byHop.get(n.hop) ?? [n];
    const idx = siblings.findIndex((s) => s.id === n.id);
    const subtitle = isPredicted
      ? n.purple_outline
        ? 'Potential interruption · Verify'
        : 'Observed · Unchanged'
      : `Observed: ${n.health_status}`;

    nodes.push({
      id: `${isPredicted ? 'pred' : 'curr'}-${n.id}`,
      position: { x: n.hop * 200 + 20, y: idx * 92 + 20 },
      data: {
        label: (
          <div className="space-y-0.5 text-left">
            <div className="truncate font-semibold">{n.name}</div>
            <div className="text-[10px] opacity-80">{subtitle}</div>
          </div>
        ),
      },
      style: nodeStyleForState(n, isPredicted),
      draggable: false,
      selectable: false,
    });
  }

  const edges: Edge[] = edgesData.map((e) => ({
    id: `${isPredicted ? 'pred' : 'curr'}-${e.id}`,
    source: `${isPredicted ? 'pred' : 'curr'}-${e.source}`,
    target: `${isPredicted ? 'pred' : 'curr'}-${e.target}`,
    animated: isPredicted,
    style: { stroke: isPredicted ? '#7C3AED' : '#94A3B8', strokeWidth: 1.5 },
  }));

  return { nodes, edges };
}

export function WhatIfVisualizer({ simulation }: { simulation: WhatIfSimulationResult }) {
  const currentFlow = buildFlow(
    simulation.current_infrastructure.nodes,
    simulation.current_infrastructure.edges,
    false,
  );
  const predictedFlow = buildFlow(
    simulation.predicted_scenario.nodes,
    simulation.predicted_scenario.edges,
    true,
  );

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3 rounded-xl border border-[#E5E7EB] bg-[#F8FAFC] px-3.5 py-2 text-[11px] text-[#475569]">
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-full bg-[#10B981]" /> Observed healthy
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-full bg-[#EF4444]" /> Observed unavailable
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-full bg-[#F59E0B]" /> Observed degraded
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-sm border-2 border-[#7C3AED] bg-white" /> Potentially affected by action
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-full bg-[#94A3B8]" /> Unknown / insufficient evidence
        </span>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div className="rounded-2xl border border-[#E5E7EB]/80 bg-[#FFFFFF] p-3">
          <div className="mb-2 flex items-center justify-between">
            <span className="text-xs font-semibold text-[#111827]">Current Infrastructure</span>
            <span className="rounded-full bg-[#F1F5F9] px-2 py-0.5 text-[10px] font-medium text-[#475569]">
              Current observations
            </span>
          </div>
          <div className="h-56 w-full rounded-xl border border-[#E5E7EB]/60 bg-[#FAFAFC]">
            {currentFlow.nodes.length > 0 ? (
              <ReactFlow nodes={currentFlow.nodes} edges={currentFlow.edges} fitView proOptions={{ hideAttribution: true }}>
                <Background gap={16} size={1} color="#E2E8F0" />
              </ReactFlow>
            ) : (
              <div className="flex h-full items-center justify-center text-xs text-[#64748B]">
                No service topology linked to this incident.
              </div>
            )}
          </div>
        </div>

        <div className="rounded-2xl border border-[#7C3AED]/25 bg-[#FFFFFF] p-3">
          <div className="mb-2 flex items-center justify-between">
            <span className="text-xs font-semibold text-[#111827]">Predicted Scenario</span>
            <span className="rounded-full bg-[#F3E8FF] px-2 py-0.5 text-[10px] font-medium text-[#6D28D9]">
              Predicted · Verification required
            </span>
          </div>
          <div className="h-56 w-full rounded-xl border border-[#E5E7EB]/60 bg-[#FAFAFC]">
            {predictedFlow.nodes.length > 0 ? (
              <ReactFlow nodes={predictedFlow.nodes} edges={predictedFlow.edges} fitView proOptions={{ hideAttribution: true }}>
                <Background gap={16} size={1} color="#E2E8F0" />
              </ReactFlow>
            ) : (
              <div className="flex h-full items-center justify-center text-xs text-[#64748B]">
                No topology prediction available.
              </div>
            )}
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
        <div className="rounded-xl border border-[#E5E7EB] bg-[#FFFFFF] p-3.5 text-xs">
          <div className="flex items-center gap-1.5 font-semibold text-[#111827]">
            <AlertTriangle className="h-3.5 w-3.5 text-[#F59E0B]" /> Potential Interruption & Impact
          </div>
          <p className="mt-1.5 text-[#475569]">{simulation.temporary_disruption_risk}</p>
          <div className="mt-2 flex flex-wrap gap-1.5">
            {simulation.potentially_affected_services.map((svc) => (
              <span key={svc} className="rounded-md bg-[#F3E8FF] px-2 py-0.5 text-[11px] font-medium text-[#6D28D9]">
                {svc}
              </span>
            ))}
          </div>
        </div>

        <div className="rounded-xl border border-[#E5E7EB] bg-[#FFFFFF] p-3.5 text-xs">
          <div className="flex items-center gap-1.5 font-semibold text-[#111827]">
            <CheckCircle2 className="h-3.5 w-3.5 text-[#10B981]" /> Dependencies & Verification
          </div>
          <p className="mt-1.5 text-[#475569]">
            Upstream prerequisites:{' '}
            {simulation.upstream_dependencies.length > 0
              ? simulation.upstream_dependencies.map((u) => `${u.name} (${u.health_status})`).join(', ')
              : 'None registered'}
          </p>
          {simulation.missing_information.length > 0 && (
            <div className="mt-2 flex items-start gap-1.5 text-[11px] text-[#64748B]">
              <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#64748B]" />
              <span>{simulation.missing_information.join(' ')}</span>
            </div>
          )}
          {simulation.missing_capabilities.length > 0 && (
            <div className="mt-2 flex items-start gap-1.5 text-[11px] text-[#B91C1C]">
              <ShieldAlert className="mt-0.5 h-3.5 w-3.5 shrink-0" />
              <span>Missing capability: {simulation.missing_capabilities.join(', ')}</span>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
