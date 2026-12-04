// Shared by DownloadTable and DownloadLink: the generated file lists and the one size format.
// Data: site/public/downloads/<repo>.json, written by site/scripts/export_downloads.py (python/mvis_site/downloads.py).
const all = import.meta.glob('../../public/downloads/*.json', { eager: true }) as Record<string, { default: any }>;

export type Repo = 'datasets' | 'community';

export function files(repo: Repo): any[] {
  const list = all[`../../public/downloads/${repo}.json`]?.default;
  if (!list) throw new Error(`no download list ${repo}`);
  return list.files;
}

export const size = (b: number) =>
  b >= 1e9 ? `${(b / 1e9).toFixed(1)} GB` : b >= 1e6 ? `${(b / 1e6).toFixed(1)} MB` : b >= 1e3 ? `${(b / 1e3).toFixed(1)} kB` : `${b} B`;
