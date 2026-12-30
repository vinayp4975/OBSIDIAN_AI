import { Eye, EyeOff, Loader2, Shield } from 'lucide-react';
import { useEffect, useState, type FormEvent } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import { ApiClientError } from '../../services/apiClient';

export function LoginPage() {
  const {
    user,
    initializing,
    sessionExpired,
    backendAvailable,
    databaseStatus,
    authError,
    devAccessEnabled,
    enterDevWorkspace,
    retryAuthInit,
    login,
    clearSessionExpired,
  } = useAuth();
  const navigate = useNavigate();

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  useEffect(() => {
    if (initializing) return;
    if (user) {
      navigate(user.role === 'PROJECT_ADMIN' ? '/admin/overview' : '/client/overview', {
        replace: true,
      });
      return;
    }
    if (devAccessEnabled && backendAvailable && databaseStatus === 'healthy') {
      void enterDevWorkspace('admin').then((devUser) => {
        navigate(devUser.role === 'PROJECT_ADMIN' ? '/admin/overview' : '/client/overview', {
          replace: true,
        });
      });
    }
  }, [user, initializing, devAccessEnabled, backendAvailable, databaseStatus, enterDevWorkspace, navigate]);

  if (devAccessEnabled && backendAvailable && databaseStatus === 'healthy') {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#F7F7FB] text-sm text-[#64748B]">
        Entering development workspace...
      </div>
    );
  }

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    clearSessionExpired();
    setErrorMessage(null);

    const trimmedEmail = email.trim();
    if (!trimmedEmail || !trimmedEmail.includes('@')) {
      setErrorMessage('Please enter a valid email address.');
      return;
    }
    if (!password) {
      setErrorMessage('Please enter your password.');
      return;
    }

    setSubmitting(true);
    try {
      const authenticated = await login(trimmedEmail, password);
      navigate(
        authenticated.role === 'PROJECT_ADMIN' ? '/admin/overview' : '/client/overview',
        { replace: true },
      );
    } catch (err) {
      if (err instanceof ApiClientError) {
        setErrorMessage(err.message);
      } else {
        setErrorMessage('Unable to sign in. Please try again.');
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-[#F7F7FB] px-4 py-12 text-[#111827]">
      <div className="w-full max-w-md rounded-2xl border border-[#E5E7EB] bg-[#FFFFFF] p-8 shadow-sm">
        <div className="flex flex-col items-center text-center">
          <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-[#F0E9FF] text-[#7C3AED]">
            <Shield className="h-6 w-6" aria-hidden="true" />
          </div>
          <h1 className="mt-4 text-xl font-semibold tracking-tight text-[#111827]">OBSIDIAN AI</h1>
          <p className="mt-1 text-[11px] font-medium uppercase tracking-widest text-[#7C3AED]">
            FROM INCIDENT DETECTION TO VERIFIED RESOLUTION.
          </p>
          <p className="mt-2 text-sm text-[#64748B]">Sign in to your workspace.</p>
        </div>

        {!backendAvailable || databaseStatus === 'unhealthy' ? (
          <div
            role="alert"
            className="mt-5 rounded-xl border border-[#EF4444]/30 bg-[#EF4444]/10 px-4 py-3 text-xs text-[#B91C1C]"
          >
            <p className="font-medium">
              {authError || 'Backend or PostgreSQL database is currently unavailable.'}
            </p>
            <button
              type="button"
              onClick={() => void retryAuthInit()}
              className="mt-2 font-semibold underline hover:text-[#991B1B]"
            >
              Retry Connection
            </button>
          </div>
        ) : null}

        {sessionExpired ? (
          <div
            role="status"
            className="mt-5 rounded-xl border border-[#F59E0B]/30 bg-[#F59E0B]/10 px-4 py-3 text-xs font-medium text-[#92400E]"
          >
            Your session expired. Please sign in again.
          </div>
        ) : null}

        {errorMessage ? (
          <div
            role="alert"
            className="mt-5 rounded-xl border border-[#EF4444]/30 bg-[#EF4444]/10 px-4 py-3 text-xs font-medium text-[#B91C1C]"
          >
            {errorMessage}
          </div>
        ) : null}

        <form onSubmit={(e) => void handleSubmit(e)} className="mt-6 space-y-4" noValidate>
          <div>
            <label htmlFor="email" className="block text-xs font-medium text-[#111827]">
              Email address
            </label>
            <input
              id="email"
              name="email"
              type="email"
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="name@organization.com"
              disabled={submitting}
              className="mt-1.5 w-full rounded-xl border border-[#E5E7EB] bg-[#FFFFFF] px-3.5 py-2.5 text-sm text-[#111827] placeholder-[#94A3B8] outline-none transition focus:border-[#7C3AED] focus:ring-2 focus:ring-[#F0E9FF]"
            />
          </div>

          <div>
            <label htmlFor="password" className="block text-xs font-medium text-[#111827]">
              Password
            </label>
            <div className="relative mt-1.5">
              <input
                id="password"
                name="password"
                type={showPassword ? 'text' : 'password'}
                autoComplete="current-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Enter your password"
                disabled={submitting}
                className="w-full rounded-xl border border-[#E5E7EB] bg-[#FFFFFF] py-2.5 pl-3.5 pr-10 text-sm text-[#111827] placeholder-[#94A3B8] outline-none transition focus:border-[#7C3AED] focus:ring-2 focus:ring-[#F0E9FF]"
              />
              <button
                type="button"
                onClick={() => setShowPassword((prev) => !prev)}
                className="absolute inset-y-0 right-0 flex items-center px-3 text-[#64748B] hover:text-[#111827]"
                aria-label={showPassword ? 'Hide password' : 'Show password'}
              >
                {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
              </button>
            </div>
          </div>

          <button
            type="submit"
            disabled={submitting}
            className="mt-2 flex w-full items-center justify-center gap-2 rounded-xl bg-[#7C3AED] px-4 py-2.5 text-sm font-medium text-white transition hover:bg-[#6D28D9] disabled:opacity-60"
          >
            {submitting ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : null}
            <span>{submitting ? 'Signing in...' : 'Sign in'}</span>
          </button>
        </form>
      </div>
    </div>
  );
}
