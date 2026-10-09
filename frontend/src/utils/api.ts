import { axiosInstance } from "@/redux/axios";
import { contract } from "@/types/contract";
import type {
  FilterValues,
  GetPath,
  GetResponse,
  Query,
} from "@/types/contracts";

export async function get<P extends GetPath>(
  path: P,
  query?: Query<P>,
  signal?: AbortSignal,
): Promise<GetResponse<P>> {
  return (
    await axiosInstance.get<GetResponse<P>>(path, { params: query, signal })
  ).data;
}
export function queryFor<P extends GetPath>(
  path: P,
  values: FilterValues,
): Query<P> {
  const result: Record<string, string | number | boolean> = {};
  for (const field of contract[`GET ${path}`]?.filters ?? []) {
    const value = values[field.name]?.trim();
    if (!value) continue;
    if (field.type === "integer" || field.type === "number") {
      const number = Number(value);
      if (
        !Number.isFinite(number) ||
        (field.type === "integer" && !Number.isInteger(number)) ||
        (field.min != null && number < field.min) ||
        (field.max != null && number > field.max)
      )
        throw new Error(`Check ${field.name.replaceAll("_", " ")}.`);
      result[field.name] = number;
    } else if (field.type === "boolean") result[field.name] = value === "true";
    else {
      if (field.options && !field.options.includes(value))
        throw new Error(`Choose a valid ${field.name.replaceAll("_", " ")}.`);
      if (
        field.format === "uuid" &&
        !/^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(value)
      )
        throw new Error(`Enter a valid ${field.name.replaceAll("_", " ")}.`);
      if (field.maxLength && value.length > field.maxLength)
        throw new Error(`${field.name.replaceAll("_", " ")} is too long.`);
      result[field.name] = value;
    }
  }
  if (values.date_from && values.date_to && values.date_from > values.date_to)
    throw new Error("The start date must be before the end date.");
  if (
    (path.startsWith("/api/reports") ||
      path === "/api/roster/managers" ||
      path === "/api/punches/unmatched") &&
    !values.report_id &&
    Boolean(values.date_from) !== Boolean(values.date_to)
  )
    throw new Error("Choose both a start date and an end date.");
  return result as Query<P>;
}
