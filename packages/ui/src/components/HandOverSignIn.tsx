"use client";

import { useEffect, useState, type FormEvent } from "react";

import Button from "@/components/ui/Button";
import { fillHandOver, getHandOverFields, type HandOverField } from "@/lib/api";

// The sign-in form of a hand-over's page in the person's browser (GET
// /browser/hand-over/{id}/fields), asked in the chat as a form of its own:
// an email, a password, a code. Their extension puts each answer in its
// field there and sends the form (POST /browser/hand-over/{id}/fill), so the
// page never has to come up in front of them. What is typed goes straight to
// that page: it is never kept, logged or shown to the Executive. Once the
// page is past its sign-in, the extension says Done by itself.

const KIND_INPUT: Record<string, { type: string; autoComplete: string; inputMode?: "email" | "tel" | "numeric" }> = {
  // Never saved or suggested as this site's own sign-in: they are another site's.
  email: { type: "email", autoComplete: "off", inputMode: "email" },
  phone: { type: "tel", autoComplete: "off", inputMode: "tel" },
  password: { type: "password", autoComplete: "new-password" },
  code: { type: "text", autoComplete: "one-time-code", inputMode: "numeric" },
  text: { type: "text", autoComplete: "off" },
};

function placeholder(field: HandOverField): string {
  if (field.label) return field.label;
  if (field.kind === "email") return "Email";
  if (field.kind === "phone") return "Phone number";
  if (field.kind === "password") return "Password";
  if (field.kind === "code") return "Code";
  return "Username";
}

/** How often it looks for the page's sign-in boxes while it has none (the
 *  page may show a "Sign in" button first, or not be handed over yet). */
const RECHECK_MS = 4000;
/** How many times it looks before it stops: a step with no sign-in boxes
 *  (approve on your phone, a "prove you're human" check) never gets any. */
const RECHECKS = 15;

export default function HandOverSignIn({ id }: { id: string }) {
  const [site, setSite] = useState("");
  const [fields, setFields] = useState<HandOverField[] | null>(null);
  const [values, setValues] = useState<Record<number, string>>({});
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<string | null>(null);
  const [filled, setFilled] = useState(false);
  const [again, setAgain] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    getHandOverFields(id, controller.signal)
      .then((got) => {
        setSite(got.site);
        setFields(got.ok ? got.fields : []);
        setValues({});
      })
      .catch(() => {
        if (!controller.signal.aborted) setFields([]);
      });
    return () => controller.abort();
  }, [id, again]);

  useEffect(() => {
    if (filled || fields === null || fields.length || again >= RECHECKS) return;
    const t = setTimeout(() => setAgain((n) => n + 1), RECHECK_MS);
    return () => clearTimeout(t);
  }, [filled, fields, again]);

  async function fill(event: FormEvent) {
    event.preventDefault();
    if (!fields || busy) return;
    const answers = fields
      .filter((f) => (values[f.ref] ?? "") !== "")
      .map((f) => ({ ...f, value: values[f.ref] ?? "" }));
    if (!answers.length) return;
    setBusy(true);
    setNote(null);
    const result = await fillHandOver(id, answers, site);
    setBusy(false);
    if (result.ok) {
      setFilled(true);
      setValues({});
    } else {
      setNote(result.error || "That didn't go in. Try again.");
    }
  }

  if (!fields || !fields.length || !site) return null;
  if (filled) {
    return (
      <div className="flex flex-wrap items-center gap-2 text-sm text-fg">
        <span>Sent. I&apos;ll carry on once it goes through.</span>
        <button
          type="button"
          onClick={() => {
            setFilled(false);
            setAgain((n) => n + 1);
          }}
          className="font-semibold text-accent hover:underline"
        >
          Fill in another
        </button>
      </div>
    );
  }
  const onlyCode = fields.every((f) => f.kind === "code");
  return (
    <form onSubmit={fill} className="space-y-2" autoComplete="off">
      {/* The page's full address, so they see which site it really is
          before they type into it. */}
      <p className="text-sm text-fg">
        For <span className="font-semibold break-all">{site}</span>
      </p>
      {fields.map((field) => {
        const look = KIND_INPUT[field.kind] ?? KIND_INPUT.text;
        return (
          <input
            key={field.ref}
            type={look.type}
            inputMode={look.inputMode}
            autoComplete={look.autoComplete}
            autoCapitalize="none"
            autoCorrect="off"
            spellCheck={false}
            maxLength={300}
            aria-label={placeholder(field)}
            placeholder={placeholder(field)}
            value={values[field.ref] ?? ""}
            onChange={(e) => setValues((now) => ({ ...now, [field.ref]: e.target.value }))}
            className="block w-full rounded-xl border border-line bg-surface px-3 py-2 text-[15px] text-fg placeholder:text-fg-subtle focus:outline-none focus:ring-2 focus:ring-accent/50"
          />
        );
      })}
      <div className="flex flex-wrap items-center gap-2">
        <Button type="submit" variant="primary" disabled={busy || fields.every((f) => !(values[f.ref] ?? ""))}>
          {onlyCode ? "Send code" : "Sign in"}
        </Button>
        <span className="text-sm text-fg-muted">Goes only into that page. It isn&apos;t kept.</span>
      </div>
      {note && <p className="text-sm text-rose-500" role="alert">{note}</p>}
    </form>
  );
}
