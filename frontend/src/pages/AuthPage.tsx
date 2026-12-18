import { FormEvent, useState } from "react";
import { useSession } from "../session";
import { photos } from "../shared";

/* Connexion et création de compte client (auth-service). */
/* La redirection après connexion est faite par App dès que la session existe. */
export default function AuthPage({ notify }: { notify: (message: string) => void }) {
  const { login, register } = useSession();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setError("");
    if (mode === "register") {
      if (password.length < 12) return setError("Your password must contain at least 12 characters.");
      if (password !== confirm) return setError("The two passwords do not match.");
    }
    setPending(true);
    try {
      if (mode === "login") await login(email.trim(), password);
      else await register(email.trim(), password);
      notify(mode === "login" ? "Welcome back" : "Your account has been created");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Something went wrong.");
    } finally {
      setPending(false);
    }
  };

  const switchMode = (next: "login" | "register") => {
    setMode(next);
    setError("");
    setPassword("");
    setConfirm("");
  };

  return (
    <div className="grid min-h-[calc(100vh-108px)] lg:grid-cols-2">
      <div className="hidden overflow-hidden lg:block">
        <img src={photos.studio} alt="" className="h-full w-full object-cover" />
      </div>
      <div className="flex items-center justify-center px-6 py-16">
        <div className="w-full max-w-md">
          <p className="eyebrow">{mode === "login" ? "Welcome back" : "Join VESTIA"}</p>
          <h1 className="mt-4 font-serif text-5xl">{mode === "login" ? "Sign in" : "Create an account"}</h1>
          <p className="mt-4 text-sm leading-6 text-[#77736D]">
            {mode === "login"
              ? "Access your orders, payments and notifications."
              : "Save your bag, follow your orders and check out faster."}
          </p>

          <div className="mt-9 grid grid-cols-2 border-b border-[#EAE7E2]" role="tablist">
            {(["login", "register"] as const).map((tab) => (
              <button
                key={tab}
                role="tab"
                aria-selected={mode === tab}
                onClick={() => switchMode(tab)}
                className={`pb-3 text-[10px] tracking-[.14em] uppercase ${mode === tab ? "border-b-2 border-[#171717]" : "text-[#77736D]"}`}
              >
                {tab === "login" ? "Sign in" : "Register"}
              </button>
            ))}
          </div>

          <form onSubmit={submit} className="mt-8 space-y-5" noValidate>
            <Field label="Email address">
              <input
                type="email"
                required
                autoComplete="email"
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                className="input"
              />
            </Field>
            <Field label="Password" hint={mode === "register" ? "12 characters minimum" : undefined}>
              <input
                type="password"
                required
                autoComplete={mode === "login" ? "current-password" : "new-password"}
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                className="input"
              />
            </Field>
            {mode === "register" && (
              <Field label="Confirm password">
                <input
                  type="password"
                  required
                  autoComplete="new-password"
                  value={confirm}
                  onChange={(event) => setConfirm(event.target.value)}
                  className="input"
                />
              </Field>
            )}
            {error && (
              <p role="alert" className="bg-[#f2e7e2] px-4 py-3 text-sm text-[#8a352d]">
                {error}
              </p>
            )}
            <button
              type="submit"
              disabled={pending || !email || !password}
              className="btn w-full bg-[#171717] text-white disabled:opacity-50"
            >
              {pending ? "Please wait…" : mode === "login" ? "Sign in" : "Create my account"}
            </button>
          </form>
        </div>
      </div>
    </div>
  );
}

export function Field({ label, hint, children }: { label: string; hint?: string; children: React.ReactNode }) {
  return (
    <label className="block">
      <span className="flex justify-between text-[10px] tracking-[.14em] uppercase">
        {label}
        {hint && <span className="normal-case tracking-normal text-[#77736D]">{hint}</span>}
      </span>
      <span className="mt-2 block">{children}</span>
    </label>
  );
}
