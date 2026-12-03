export type UserRole = 'PROJECT_ADMIN' | 'CLIENT_ADMIN';

export interface OrganizationBrief {
  id: string;
  org_key: string;
  name: string;
  is_active: boolean;
}

export interface AuthUser {
  id: string;
  email: string;
  display_name: string;
  role: UserRole;
  is_active: boolean;
  last_login_at: string | null;
  created_at: string;
}

export interface AuthMeData {
  user: AuthUser;
  organizations: OrganizationBrief[];
}

export interface LoginResponseData extends AuthMeData {
  csrf_token: string;
}
