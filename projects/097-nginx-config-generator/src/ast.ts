/**
 * A tiny abstract syntax tree for nginx configuration plus a pretty-printer.
 *
 * nginx config is a tree of *directives* (`name arg arg;`) and *blocks*
 * (`name arg { ... }`). Building the tree first and printing it second keeps
 * the generator free of string concatenation and indentation bookkeeping,
 * and guarantees braces are always balanced.
 */

export type Node = Directive | Block | Comment | BlankLine;

export interface Directive {
  type: "directive";
  name: string;
  args: string[];
}

export interface Block {
  type: "block";
  name: string;
  args: string[];
  children: Node[];
}

export interface Comment {
  type: "comment";
  text: string;
}

export interface BlankLine {
  type: "blank";
}

// ---- small constructors so the generator reads like the output ------------

export const d = (name: string, ...args: (string | number)[]): Directive => ({
  type: "directive",
  name,
  args: args.map(String),
});

export const block = (name: string, args: (string | number)[], children: (Node | false | null | undefined)[]): Block => ({
  type: "block",
  name,
  args: args.map(String),
  // Allow `cond && d(...)` inside child lists; falsy entries are dropped.
  children: children.filter((c): c is Node => Boolean(c)),
});

export const comment = (text: string): Comment => ({ type: "comment", text });
export const blank = (): BlankLine => ({ type: "blank" });

/**
 * Characters that end or break an unquoted token. Variables (`$host`) and
 * regex locations (`\.(css|js)$`) are fine bare, as in hand-written configs.
 */
const NEEDS_QUOTES = /[\s;{}#"']/;

/**
 * Quote an argument if it contains characters nginx would treat as syntax.
 * Inside double quotes nginx only interprets `\"` and `\\` escapes.
 */
export function quoteArg(arg: string): string {
  if (arg === "") return '""';
  if (!NEEDS_QUOTES.test(arg)) return arg;
  // Single-quoted args written intentionally (e.g. map key '') pass through.
  if (/^'[^']*'$/.test(arg)) return arg;
  return `"${arg.replace(/\\/g, "\\\\").replace(/"/g, '\\"')}"`;
}

/**
 * Print a node list. Within a run of consecutive directives, names are padded
 * to a common width so values line up, as hand-written configs usually are.
 */
export function render(nodes: Node[], indent = "    ", depth = 0): string {
  const pad = indent.repeat(depth);
  const lines: string[] = [];

  // Pre-compute alignment width for each run of adjacent directives.
  const widths = new Map<number, number>();
  for (let i = 0; i < nodes.length; ) {
    let j = i;
    let width = 0;
    while (j < nodes.length && nodes[j]!.type === "directive") {
      width = Math.max(width, (nodes[j] as Directive).name.length);
      j++;
    }
    for (let k = i; k < j; k++) widths.set(k, width);
    i = j === i ? i + 1 : j;
  }

  nodes.forEach((node, i) => {
    switch (node.type) {
      case "blank":
        lines.push("");
        break;
      case "comment":
        for (const line of node.text.split("\n")) lines.push(`${pad}# ${line}`.trimEnd());
        break;
      case "directive": {
        const name = node.args.length ? node.name.padEnd(widths.get(i) ?? 0) : node.name;
        const args = node.args.map(quoteArg).join(" ");
        lines.push(`${pad}${name}${args ? " " + args : ""};`);
        break;
      }
      case "block": {
        const head = [node.name, ...node.args.map(quoteArg)].join(" ");
        lines.push(`${pad}${head} {`);
        if (node.children.length) lines.push(render(node.children, indent, depth + 1));
        lines.push(`${pad}}`);
        break;
      }
    }
  });
  return lines.join("\n");
}
