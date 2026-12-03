import { Background, Controls, Handle, MarkerType, Position, ReactFlow, type Edge, type Node } from '@xyflow/react';
import { Server } from 'lucide-react';
import { useMemo } from 'react';
import type { ServiceItem, TopologyData } from '../../types/operations';

interface ServiceNodeData extends Record<string, unknown> {
  service: ServiceItem;
}

const HEALTH_STYLE: Record<ServiceItem['health_status'], { bg: string; border: string; dot: string; label: string }> = {
  healthy: { bg: 'bg-[#ECFDF5]', border: 'border-[#16A34A]/40', dot: 'bg-[#16A34A]', label: 'Healthy' },
  degraded: { bg: 'bg-[#FFFBEB]', border: 'border-[#F59E0B]/45', dot: 'bg-[#F59E0B]', label: 'Degraded' },
  unhealthy: { bg: 'bg-[#FEF2F2]', border: 'border-[#EF4444]/45', dot: 'bg-[#EF4444]', label: 'Failed' },
  unreachable: { bg: 'bg-[#FEF2F2]', border: 'border-[#EF4444]/45', dot: 'bg-[#EF4444]', label: 'Unreachable' },
  unknown: { bg: 'bg-[#F8FAFC]', border: 'border-[#CBD5E1]', dot: 'bg-[#94A3B8]', label: 'Unknown' },
};

function ServiceNode({ data }: { data: ServiceNodeData }) {
  const style = HEALTH_STYLE[data.service.health_status] ?? HEALTH_STYLE.unknown;
  return (
    <div
      className={`min-w-[148px] rounded-xl border px-3 py-2 shadow-xs transition hover:shadow-sm ${style.bg} ${style.border}`}
    >
      <Handle type="target" position={Position.Top} className="!h-2 !w-2 !bg-[#94A3B8]" />
      <div className="flex items-center gap-2">
        <Server className="h-3.5 w-3.5 shrink-0 text-[#475569]" aria-hidden="true" />
        <div className="min-w-0">
          <div className="truncate text-xs font-semibold text-[#111827]">{data.service.name}</div>
          <div className="mt-0.5 flex items-center gap-1.5 text-[10px] font-medium text-[#475569]">
            <span className={`h-1.5 w-1.5 rounded-full ${style.dot}`} />
            <span>{style.label}</span>
          </div>
        </div>
      </div>
      <Handle type="source" position={Position.Bottom} className="!h-2 !w-2 !bg-[#94A3B8]" />
    </div>
  );
}

const NODE_TYPES = { serviceNode: ServiceNode };

interface TopologyGraphProps {
  topology: TopologyData;
  onSelectService?: (service: ServiceItem) => void;
  heightClass?: string;
}

export function TopologyGraph({
  topology,
  onSelectService,
  heightClass = 'h-60',
}: TopologyGraphProps) {
  const { nodes, edges } = useMemo(() => {
    const cols = Math.max(2, Math.ceil(Math.sqrt(topology.services.length || 1)));
    const builtNodes: Node<ServiceNodeData>[] = topology.services.map((svc, idx) => {
      const col = idx % cols;
      const row = Math.floor(idx / cols);
      return {
        id: svc.id,
        type: 'serviceNode',
        position: { x: col * 200 + 24, y: row * 100 + 20 },
        data: { service: svc },
      };
    });

    const builtEdges: Edge[] = topology.dependencies.map((dep) => ({
      id: dep.id,
      source: dep.service_id,
      target: dep.depends_on_service_id,
      animated: false,
      markerEnd: { type: MarkerType.ArrowClosed, color: '#94A3B8' },
      style: { stroke: '#94A3B8', strokeWidth: 1.5 },
    }));

    return { nodes: builtNodes, edges: builtEdges };
  }, [topology]);

  if (topology.services.length === 0) {
    return (
      <div className={`flex ${heightClass} items-center justify-center rounded-xl border border-dashed border-[#E5E7EB] bg-[#F7F7FB]/60 text-xs text-[#64748B]`}>
        No services registered yet. Register services in Infrastructure to view topology.
      </div>
    );
  }

  return (
    <div className={`${heightClass} w-full overflow-hidden rounded-xl border border-[#E5E7EB]/70 bg-[#FAFAFD]`}>
      <ReactFlow
        nodes={nodes}
        edges={edges}
        nodeTypes={NODE_TYPES}
        fitView
        fitViewOptions={{ padding: 0.2 }}
        proOptions={{ hideAttribution: true }}
        onNodeClick={(_event, node) => {
          if (onSelectService) {
            onSelectService((node.data as ServiceNodeData).service);
          }
        }}
      >
        <Background color="#E5E7EB" gap={18} />
        <Controls showInteractive={false} />
      </ReactFlow>
    </div>
  );
}
