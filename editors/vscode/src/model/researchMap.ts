import Ajv from 'ajv';
import { parseJson } from '../cli/output';
import { decodeSvgText, escapeHtml, parseSchedule } from './events';
import { fullProblem, type FullRead } from './full';
import type { ViewNode } from './views';

export const RESEARCH_MAP_SOURCE = 'steward research map --format json';
export const RESEARCH_MAP_SVG = ['steward', 'research', 'map', '--format', 'svg'] as const;
export const CHARTS_SOURCE = 'steward charts --format json';

const KIND_LABELS = {
  question: 'Questions',
  'research record': 'Research Records',
  'prior work': 'Prior Work',
  study: 'Studies',
  benchmark: 'Benchmarks',
  run: 'Runs',
  result: 'Results',
  validation: 'Validations',
  paper: 'Papers',
  talk: 'Talks',
} as const;

const MARK_LABELS = {
  'dead-end': 'Dead end',
  contradicts: 'Contradicts',
  superseded: 'Superseded',
  stale: 'Stale',
} as const;

type ResearchKind = keyof typeof KIND_LABELS;
type ResearchMark = keyof typeof MARK_LABELS;

interface ResearchNode {
  readonly id: string;
  readonly kind: ResearchKind;
  readonly title: string;
  readonly path: string;
  readonly state: string;
  readonly marks: readonly ResearchMark[];
}

export interface ResearchMapDocument {
  readonly nodes: readonly ResearchNode[];
}

export interface Chart {
  readonly id: string;
  readonly title: string;
  readonly argv: readonly string[];
  readonly available: boolean;
  readonly reason: string | null;
  readonly source: readonly string[];
}

export interface ChartsDocument {
  readonly charts: readonly Chart[];
}

const ajv = new Ajv({ ownProperties: true });
const string = { type: 'string' };
const strings = { type: 'array', items: string };
const validateMap = ajv.compile<ResearchMapDocument>({
  type: 'object',
  required: ['schema', 'nodes', 'edges', 'dangling'],
  properties: {
    schema: { const: 'steward.research_map/0.1' },
    nodes: {
      type: 'array',
      items: {
        type: 'object',
        required: ['id', 'kind', 'title', 'path', 'state', 'marks'],
        properties: {
          id: string, kind: { enum: Object.keys(KIND_LABELS) }, title: string, path: string, state: string,
          marks: { type: 'array', items: { enum: Object.keys(MARK_LABELS) } },
        },
      },
    },
    edges: { type: 'array' },
    dangling: { type: 'array' },
  },
});
const validateCharts = ajv.compile<ChartsDocument>({
  type: 'object',
  required: ['schema', 'project', 'charts'],
  properties: {
    schema: { const: 'steward.charts/0.1' },
    project: string,
    charts: {
      type: 'array',
      items: {
        type: 'object',
        required: ['id', 'title', 'argv', 'available', 'reason', 'source'],
        properties: {
          id: string, title: string, argv: { ...strings, minItems: 1 }, available: { type: 'boolean' },
          reason: { type: ['string', 'null'] }, source: strings,
        },
      },
    },
  },
});

export function parseResearchMap(stdout: string): ResearchMapDocument | undefined {
  const result = parseJson(stdout, validateMap);
  return result.kind === 'valid' ? result.value : undefined;
}

export function parseCharts(stdout: string): ChartsDocument | undefined {
  const result = parseJson(stdout, validateCharts);
  return result.kind === 'valid' ? result.value : undefined;
}

export interface ChartImage {
  readonly svg: string;
  readonly title: string;
  readonly description?: string;
}

export function parseChartImage(stdout: string): ChartImage | undefined {
  const described = parseSchedule(stdout);
  if (described) return described;

  // The run and token bar charts use a root aria-label and title elements on individual bars.
  const svg = stdout.trim();
  const opening = /^<svg\s[^>]*>/.exec(svg)?.[0];
  if (!opening?.includes('xmlns="http://www.w3.org/2000/svg"') || !svg.endsWith('</svg>')) return undefined;
  const label = /\saria-label="([^"]+)"/.exec(opening)?.[1];
  return label ? { svg, title: decodeSvgText(label) } : undefined;
}

export function chartHtml(image: ChartImage, title: string): string {
  const uri = Buffer.from(image.svg, 'utf8').toString('base64');
  const description = image.description
    ? `<details><summary>Text alternative</summary><p>${escapeHtml(image.description)}</p></details>`
    : '';
  return `<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; base-uri 'none'; form-action 'none'">
<title>${escapeHtml(title)}</title>
</head>
<body>
<h1>${escapeHtml(title)}</h1>
<img src="data:image/svg+xml;base64,${uri}" width="100%" alt="${escapeHtml(image.title)}">
${description}
</body>
</html>`;
}

interface ProjectInput<T> {
  readonly root: string;
  readonly name: string;
  readonly supported: boolean;
  readonly read?: FullRead<T>;
}

interface MapInput extends ProjectInput<ResearchMapDocument> {
  readonly image?: FullRead<ChartImage>;
}

export function researchMapNodes(inputs: readonly MapInput[]): ViewNode[] {
  return inputs.flatMap(({ root, name, supported, read, image }) => {
    const note = (label: string): ViewNode => ({ id: `${root}/research-map/note`, kind: 'research-map-note', root, label });
    const children: ViewNode[] = [];
    if (!supported) {
      children.push(note('Research map needs a CLI that offers steward research map (0.26 or newer).'));
    } else {
      children.push({
        id: `${root}/research-map/image`, kind: 'research-map-image', root, label: 'Open Research Map',
        icon: { codicon: 'graph' },
        description: image?.kind === 'ready' ? undefined : fullProblem(image?.kind ?? 'none', RESEARCH_MAP_SVG.join(' ')),
      });
      if (read?.kind !== 'ready') children.push(note(fullProblem(read?.kind ?? 'none', RESEARCH_MAP_SOURCE)));
      else {
        const byKind = new Map<ResearchKind, ViewNode[]>();
        for (const node of read.doc.nodes) {
          const group = byKind.get(node.kind) ?? [];
          const marks = node.marks.map((mark) => MARK_LABELS[mark]);
          group.push({
            id: JSON.stringify([root, node.kind, node.id, node.path]), kind: 'research-map-file', root,
            label: node.title || node.id, description: [node.state, ...marks].filter(Boolean).join(' · '),
            tooltip: node.path, path: node.path, command: 'openFile', source: RESEARCH_MAP_SOURCE,
          });
          byKind.set(node.kind, group);
        }

        // The JSON carries no dates. It already orders the nodes newest first within each kind.
        for (const [kind, group] of byKind) {
          children.push({ id: `${root}/research-map/kind/${kind}`, kind: 'research-map-kind', root,
            label: KIND_LABELS[kind], children: group, expanded: true });
        }
        if (!byKind.size) children.push(note('No research map nodes recorded.'));
      }
    }
    return inputs.length === 1 ? children : [{
      id: `${root}/research-map`, kind: 'research-map-project', label: name, root, children, expanded: true,
    }];
  });
}

export function chartNodes(inputs: readonly ProjectInput<ChartsDocument>[]): ViewNode[] {
  return inputs.flatMap(({ root, name, supported, read }) => {
    const note = (label: string): ViewNode => ({ id: `${root}/charts/note`, kind: 'charts-note', root, label });
    let children: ViewNode[];
    if (!supported) children = [note('Charts needs a CLI that offers steward charts (0.26 or newer).')];
    else if (read?.kind !== 'ready') children = [note(fullProblem(read?.kind ?? 'none', CHARTS_SOURCE))];
    else {
      // The CLI index is ordered newest first by the release that introduced each chart.
      children = read.doc.charts.map((chart) => ({
        id: JSON.stringify([root, chart.id]), kind: 'chart', root, label: chart.title, code: chart.id,
        description: chart.available ? 'Available' : chart.reason ?? 'Unavailable',
        icon: chart.available ? { codicon: 'graph' } : { codicon: 'circle-slash', tone: 'disabled' },
      }));
      if (!children.length) children.push(note('No charts listed by the CLI.'));
    }
    return inputs.length === 1 ? children : [{
      id: `${root}/charts`, kind: 'charts-project', label: name, root, children, expanded: true,
    }];
  });
}
