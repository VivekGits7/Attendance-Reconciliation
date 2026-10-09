import { useCallback, useEffect, useRef, useState } from "react";
import axios from "axios";
import { errorMessage } from "@/redux/axios";

export function useResource<T>(
  loader: (signal: AbortSignal) => Promise<T>,
  key: string,
) {
  const loadRef = useRef(loader);
  loadRef.current = loader;
  const [data, setData] = useState<T>();
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [revision, setRevision] = useState(0);
  const refresh = useCallback(() => setRevision((value) => value + 1), []);
  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError("");
    setData(undefined);
    Promise.resolve()
      .then(() => loadRef.current(controller.signal))
      .then((result) => {
        if (!controller.signal.aborted) setData(result);
      })
      .catch((reason: unknown) => {
        if (!axios.isCancel(reason) && !controller.signal.aborted)
          setError(errorMessage(reason));
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [key, revision]);
  return { data, error, loading, refresh };
}
