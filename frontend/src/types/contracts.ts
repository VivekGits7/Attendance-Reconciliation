import type { components, paths } from "@/types/api";

export type Schema<K extends keyof components["schemas"]> =
  components["schemas"][K];
export type GetPath = {
  [P in keyof paths]: paths[P]["get"] extends undefined ? never : P;
}[keyof paths];
type Operation<P extends GetPath> = NonNullable<paths[P]["get"]>;
export type Query<P extends GetPath> =
  Operation<P> extends { parameters: { query?: infer Q } } ? Q : never;
type JsonContent<T> = T extends { content: { "application/json": infer R } }
  ? R
  : never;
export type GetResponse<P extends GetPath> =
  Operation<P> extends { responses: { 200: infer R } } ? JsonContent<R> : never;
export type FilterValues = Record<string, string>;
export interface FilterDefinition {
  name: string;
  description: string;
  type: string;
  format?: string;
  options?: string[];
  default?: string | number | boolean;
  required?: boolean;
  min?: number;
  max?: number;
  minLength?: number;
  maxLength?: number;
}
export interface EndpointContract {
  summary: string;
  filters: FilterDefinition[];
}
export type User = Schema<"UserData">;
