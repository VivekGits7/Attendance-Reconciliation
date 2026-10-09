import { readFileSync, writeFileSync } from "node:fs";

const contract = JSON.parse(readFileSync("api-contract.json", "utf8"));
function resolve(schema: Record<string, unknown>): Record<string, unknown> {
  if (schema.$ref)
    return resolve(
      contract.components.schemas[String(schema.$ref).split("/").at(-1)!],
    );
  const choices = schema.anyOf as Record<string, unknown>[] | undefined;
  if (choices)
    return {
      ...resolve(choices.find((item) => item.type !== "null") ?? choices[0]!),
      ...schema,
    };
  return schema;
}
const endpoints: Record<string, unknown> = {};
for (const [path, methods] of Object.entries(contract.paths)) {
  for (const [method, operation] of Object.entries(
    methods as Record<string, Record<string, unknown>>,
  )) {
    const parameters = (operation.parameters ?? []) as {
      name: string;
      in: string;
      required: boolean;
      description?: string;
      schema: Record<string, unknown>;
    }[];
    endpoints[`${method.toUpperCase()} ${path}`] = {
      summary: operation.summary,
      filters: parameters
        .filter((item) => item.in === "query")
        .map((item) => {
          const schema = resolve(item.schema);
          return {
            name: item.name,
            description: item.description ?? schema.description ?? "",
            type: schema.type ?? "string",
            format: schema.format,
            options: schema.enum,
            default: schema.default,
            required: item.required,
            min: schema.minimum,
            max: schema.maximum,
            minLength: schema.minLength,
            maxLength: schema.maxLength,
          };
        }),
    };
  }
}
writeFileSync(
  "src/types/contract.ts",
  `import type { EndpointContract } from '@/types/contracts';\n\nexport const contract: Record<string, EndpointContract> = ${JSON.stringify(endpoints, null, 2)};\n`,
);
