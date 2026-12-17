import { readdirSync, readFileSync } from 'node:fs';
import ts from 'typescript';
import { describe, expect, it } from 'vitest';

// The list in docs/design/README.md ("Forbidden words"). GET and POST are matched in capitals
// only, so that the ordinary words "get" and "post" stay usable.
const WORDS = /\b(endpoints?|scopes?|json|cursors?|schemas?|proxy|quarantine[ds]?|tokens?|payloads?)\b/i;
const METHODS = /\b(GET|POST)\b/;

/** Text shown only in Job detail or behind "Show technical details". */
const TECHNICAL = new Set(['screens.ts:detail']);

/** Every string and template fragment in a copy file, except keys, imports and technical blocks. */
function strings(file: string, source: string, skip: Set<string>): string[] {
  const tree = ts.createSourceFile(file, source, ts.ScriptTarget.Latest, true);
  const found: string[] = [];
  const visit = (node: ts.Node) => {
    if (ts.isImportDeclaration(node)) return;
    if (ts.isVariableDeclaration(node) && skip.has(`${file}:${node.name.getText()}`)) return;
    if (ts.isPropertyAssignment(node)) {
      if (node.name.getText() !== 'technical') visit(node.initializer);
      return;
    }
    if (ts.isStringLiteralLike(node) || ts.isTemplateHead(node) || ts.isTemplateMiddle(node) || ts.isTemplateTail(node)) {
      found.push(node.text);
    }
    ts.forEachChild(node, visit);
  };
  visit(tree);
  return found;
}

const files = readdirSync('src/copy').filter((f) => f.endsWith('.ts'));
const read = (f: string) => readFileSync(`src/copy/${f}`, 'utf8');
const forbidden = (text: string) => WORDS.test(text) || METHODS.test(text);

describe('admin-facing copy', () => {
  it.each(files)('%s uses no forbidden words', (file) => {
    const all = strings(file, read(file), TECHNICAL);
    expect(all.length).toBeGreaterThan(0);
    expect(all.filter(forbidden)).toEqual([]);
  });

  it('would catch them: the excluded Job detail block has some', () => {
    expect(strings('screens.ts', read('screens.ts'), new Set()).filter(forbidden)).not.toEqual([]);
  });

  it('uses Dashboard instead of Overview in navigation and dashboard copy', () => {
    const navAndDash = [...strings('common.ts', read('common.ts'), TECHNICAL), ...strings('dashboard.ts', read('dashboard.ts'), TECHNICAL)];
    expect(navAndDash.filter((s) => /\bOverview\b/i.test(s))).toEqual([]);
    expect(navAndDash).toContain('Dashboard');
  });
});
