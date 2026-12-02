import type { LucideIcon } from 'lucide-react';
import {
  Activity,
  AlertTriangle,
  BookOpenCheck,
  BrainCircuit,
  FileSearch,
  Flame,
  ShieldCheck,
} from 'lucide-react';

export interface NavItem {
  path: string;
  label: string;
  shortLabel: string;
  description: string;
  icon: LucideIcon;
}

export const NAVIGATION_ITEMS: NavItem[] = [
  {
    path: '/',
    label: 'Overview',
    shortLabel: 'Overview',
    description: 'Platform readiness, connectivity, and operational command summary.',
    icon: Activity,
  },
  {
    path: '/incidents',
    label: 'Incidents',
    shortLabel: 'Incidents',
    description: 'Active incident queue, severity prioritization, and timeline inspection.',
    icon: AlertTriangle,
  },
  {
    path: '/investigation',
    label: 'AI Investigation',
    shortLabel: 'Investigation',
    description: 'Evidence-grounded root cause analysis and blast radius intelligence.',
    icon: BrainCircuit,
  },
  {
    path: '/runbooks',
    label: 'Runbooks & Recovery',
    shortLabel: 'Runbooks',
    description: 'Approved remediation procedures, dry-run validation, and recovery execution.',
    icon: BookOpenCheck,
  },
  {
    path: '/failure-simulator',
    label: 'Failure Simulator',
    shortLabel: 'Simulator',
    description: 'Controlled chaos scenarios against an isolated future target environment.',
    icon: Flame,
  },
  {
    path: '/agent-control',
    label: 'Agent Control Center',
    shortLabel: 'Agent Control',
    description: 'Deterministic safety gates, autonomy policies, and human approval queues.',
    icon: ShieldCheck,
  },
  {
    path: '/audit',
    label: 'Audit & Analytics',
    shortLabel: 'Audit',
    description: 'Immutable operational audit trail, verification records, and reliability metrics.',
    icon: FileSearch,
  },
];
