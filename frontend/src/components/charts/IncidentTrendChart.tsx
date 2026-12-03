import { BarChart3 } from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import type { IncidentTrendPoint } from '../../types/system';

interface IncidentTrendChartProps {
  data: IncidentTrendPoint[];
}

export function IncidentTrendChart({ data }: IncidentTrendChartProps) {
  const hasAny = data.some((d) => d.total > 0);

  return (
    <section className="flex flex-col rounded-2xl border border-[#E5E7EB]/80 bg-[#FFFFFF] p-5 shadow-[0_2px_10px_rgba(17,24,39,0.03)]">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#F0E9FF] text-[#7C3AED]">
            <BarChart3 className="h-4 w-4" aria-hidden="true" />
          </div>
          <div>
            <h2 className="text-sm font-semibold text-[#111827]">
              Incident Trend <span className="font-normal text-[#64748B]">(Last 7 Days)</span>
            </h2>
          </div>
        </div>

        <div className="flex items-center gap-3 text-[11px] text-[#64748B]">
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2 w-2 rounded-full bg-[#7C3AED]" />
            Critical
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2 w-2 rounded-full bg-[#A78BFA]" />
            High
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2 w-2 rounded-full bg-[#DDD6FE]" />
            Medium
          </span>
        </div>
      </div>

      <div className="mt-4 h-48 w-full">
        {!hasAny ? (
          <div className="flex h-full items-center justify-center rounded-xl border border-dashed border-[#E5E7EB] bg-[#F7F7FB]/60 text-xs text-[#64748B]">
            No incidents recorded in the last 7 days.
          </div>
        ) : (
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={data} margin={{ top: 8, right: 8, left: -20, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#F1F5F9" />
              <XAxis
                dataKey="label"
                axisLine={false}
                tickLine={false}
                tick={{ fill: '#64748B', fontSize: 11 }}
              />
              <YAxis
                allowDecimals={false}
                axisLine={false}
                tickLine={false}
                tick={{ fill: '#64748B', fontSize: 11 }}
              />
              <Tooltip
                cursor={{ fill: '#F0E9FF', opacity: 0.4 }}
                contentStyle={{
                  backgroundColor: '#FFFFFF',
                  borderColor: '#E5E7EB',
                  borderRadius: '12px',
                  fontSize: '12px',
                  boxShadow: '0 4px 12px rgba(17,24,39,0.08)',
                }}
              />
              <Bar dataKey="total" name="Incidents" fill="#8B5CF6" radius={[6, 6, 0, 0]} maxBarSize={36} />
            </BarChart>
          </ResponsiveContainer>
        )}
      </div>
    </section>
  );
}
