/**
 * Public API shared by the CLI, the web form and the tests:
 * raw fields → typed values → layered config → validated nginx text.
 */
import { resolveConfig, type SiteConfig } from "./config.js";
import { parseFields, type RawFields } from "./fields.js";
import { generate, type GenerateResult } from "./generate.js";
import { findPreset } from "./presets.js";

export * from "./config.js";
export * from "./fields.js";
export * from "./generate.js";
export * from "./presets.js";
export * from "./validate.js";
export { render, quoteArg } from "./ast.js";

export interface FromFieldsOptions {
  preset?: string;
  /** Extra typed layers applied between the preset and the raw fields (e.g. a JSON file). */
  layers?: Partial<SiteConfig>[];
}

/** One call from untyped input to finished config, collecting every error. */
export function generateFromFields(fields: RawFields, options: FromFieldsOptions = {}): GenerateResult & { config: SiteConfig } {
  const presetErrors = [];
  let presetValues: Partial<SiteConfig> = {};
  if (options.preset) {
    const preset = findPreset(options.preset);
    if (preset) presetValues = preset.values;
    else presetErrors.push({ field: "preset", message: `unknown preset "${options.preset}"` });
  }
  const parsed = parseFields(fields);
  const config = resolveConfig(presetValues, ...(options.layers ?? []), parsed.values);
  const result = generate(config);
  const errors = [...presetErrors, ...parsed.errors, ...result.errors];
  return {
    config,
    ok: errors.length === 0,
    text: errors.length === 0 ? result.text : "",
    errors,
    warnings: result.warnings,
  };
}
