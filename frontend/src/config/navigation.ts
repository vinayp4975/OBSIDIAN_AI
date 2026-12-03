import type { LucideIcon } from 'lucide-react';
import {
  Activity,
  AlertTriangle,
  BarChart3,
  BookOpenCheck,
  BrainCircuit,
  Building2,
  CheckSquare,
  Flame,
  Server,
  Settings,
  ShieldCheck,
} from 'lucide-react';
import type { UserRole } from '../types/auth';

export interface NavItem {
  path: string;
  label: string;
  shortLabel: string;
  description: string;
  icon: LucideIcon;
}

export const PROJECT_ADMIN_NAV: NavItem[] = [
  {
    path: '/admin/overview',
    label: 'Overview',
    shortLabel: 'Overview',
    description: 'Platform administration, registered clients, connected environments, and platform health.',
    icon: Activity,
  },
  {
    path: '/admin/clients',
    label: 'Clients',
    shortLabel: 'Clients',
    description: 'Register client organizations, Client Admin accounts, and authorized memberships.',
    icon: Building2,
  },
  {
    path: '/admin/monitoring',
    label: 'Platform Monitoring',
    shortLabel: 'Monitoring',
    description: 'OBSIDIAN backend, PostgreSQL, schedulers, AI provider, and notification health.',
    icon: Server,
  },
  {
    path: '/admin/runbooks',
    label: 'Runbooks & Policies',
    shortLabel: 'Runbooks',
    description: 'Approved runbook templates and global safety policy limits.',
    icon: BookOpenCheck,
  },
  {
    path: '/admin/analytics',
    label: 'Analytics & Audit',
    shortLabel: 'Analytics',
    description: 'Platform client usage, monitoring activity, and administrative audit logs.',
    icon: BarChart3,
  },
  {
    path: '/admin/settings',
    label: 'Settings',
    shortLabel: 'Settings',
    description: 'Platform configuration, AI & notification provider status, and diagnostics.',
    icon: Settings,
  },
];

export const CLIENT_ADMIN_NAV: NavItem[] = [
  {
    path: '/client/overview',
    label: 'Overview',
    shortLabel: 'Overview',
    description: 'Organization infrastructure health, incidents, and pending approvals.',
    icon: Activity,
  },
  {
    path: '/client/infrastructure',
    label: 'My Infrastructure',
    shortLabel: 'Infrastructure',
    description: 'Organization services, dependencies, and resource health.',
    icon: Server,
  },
  {
    path: '/client/incidents',
    label: 'Incidents',
    shortLabel: 'Incidents',
    description: 'Report incidents, track active triage, and review resolution outcomes.',
    icon: AlertTriangle,
  },
  {
    path: '/client/investigation',
    label: 'AI Investigation',
    shortLabel: 'Investigation',
    description: 'Review AI-generated findings, supporting evidence, and root causes.',
    icon: BrainCircuit,
  },
  {
    path: '/client/recovery',
    label: 'Recovery & Runbooks',
    shortLabel: 'Recovery',
    description: 'Compare recommended recovery strategies, risks, and dry-run previews.',
    icon: BookOpenCheck,
  },
  {
    path: '/client/approvals',
    label: 'Approvals',
    shortLabel: 'Approvals',
    description: 'Review and decide pending recovery requests bound to exact plan revisions.',
    icon: CheckSquare,
  },
  {
    path: '/client/agent-control',
    label: 'Agent Control',
    shortLabel: 'Agent Control',
    description: 'Permitted operating modes, automation pause, and human takeover.',
    icon: ShieldCheck,
  },
  {
    path: '/client/failure-simulator',
    label: 'Failure Simulator',
    shortLabel: 'Simulator',
    description: 'Controlled fault injection for authorized sandbox environments.',
    icon: Flame,
  },
  {
    path: '/client/reports',
    label: 'Reports & Analytics',
    shortLabel: 'Reports',
    description: 'Organization performance metrics, incident trends, and impact reports.',
    icon: BarChart3,
  },
  {
    path: '/client/settings',
    label: 'Settings',
    shortLabel: 'Settings',
    description: 'Organization profile, account settings, and operational preferences.',
    icon: Settings,
  },
];

export function getNavigationForRole(role: UserRole | undefined): NavItem[] {
  return role === 'PROJECT_ADMIN' ? PROJECT_ADMIN_NAV : CLIENT_ADMIN_NAV;
}
