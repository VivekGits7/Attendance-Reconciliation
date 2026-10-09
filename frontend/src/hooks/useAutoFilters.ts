import { useEffect, useRef, useState } from "react";
import { errorMessage } from "@/redux/axios";
import type { FilterValues } from "@/types/contracts";

export function useAutoFilters(
  value: FilterValues,
  onChange: (next: FilterValues) => void,
  validate: (next: FilterValues) => void,
) {
  const [draft, setDraft] = useState(value);
  const [error, setError] = useState("");
  const draftRef = useRef(value);
  const timer = useRef<number | undefined>(undefined);
  const latest = useRef({ value, onChange, validate });
  latest.current = { value, onChange, validate };
  const key = JSON.stringify(value);

  useEffect(() => {
    window.clearTimeout(timer.current);
    draftRef.current = latest.current.value;
    setDraft(latest.current.value);
    setError("");
  }, [key]);
  useEffect(() => () => window.clearTimeout(timer.current), []);

  const update = (next: FilterValues, delayed = false) => {
    window.clearTimeout(timer.current);
    draftRef.current = next;
    setDraft(next);
    try {
      latest.current.validate(next);
      setError("");
    } catch (reason) {
      setError(errorMessage(reason));
      return;
    }
    const apply = () => {
      if (JSON.stringify(next) !== JSON.stringify(latest.current.value))
        latest.current.onChange(next);
    };
    if (delayed) timer.current = window.setTimeout(apply, 300);
    else apply();
  };
  const updateField = (name: string, input: string, delayed = false) =>
    update({ ...draftRef.current, [name]: input, offset: "0" }, delayed);

  return { draft, error, update, updateField };
}
