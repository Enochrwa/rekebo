/** The model curation form (S12-01), shared by web and mobile so both read text the same way. */

export interface ProfileLine {
  en: string;
  fr?: string;
  rw?: string;
}

export interface ProfileBody {
  status: 'draft' | 'published';
  truth_label: 'manufacturer' | 'reported' | 'estimated';
  source_note?: string | null;
  release_year?: number | null;
  support_until?: string | null;
  specs?: { label: string; value: string }[];
  strengths?: ProfileLine[];
  limits?: ProfileLine[];
  common_issues?: ProfileLine[];
  care_tips?: ProfileLine[];
}

export interface ProfileForm {
  truth_label: ProfileBody['truth_label'];
  source_note: string;
  release_year: string;
  support_until: string;
  specs: string;
  strengths: string;
  limits: string;
  common_issues: string;
  care_tips: string;
}

export const emptyForm = (): ProfileForm => ({ truth_label: 'estimated', source_note: '', release_year: '', support_until: '', specs: '', strengths: '', limits: '', common_issues: '', care_tips: '' });

const rows = (text: string) => text.split('\n').map((l) => l.trim()).filter(Boolean);

/** `English / French / Kinyarwanda`, one entry per line. */
export const parseLines = (text: string) =>
  rows(text).map((l) => {
    const [en = '', fr = '', rw = ''] = l.split(' / ').map((p) => p.trim());
    return { en, fr, rw };
  });

/** `Name: value`, one per line. Lines without both parts are dropped. */
export const parseSpecs = (text: string) =>
  rows(text).flatMap((l) => {
    const at = l.indexOf(':');
    const label = l.slice(0, at).trim();
    const value = l.slice(at + 1).trim();
    return at > 0 && value ? [{ label, value }] : [];
  });

const joinLines = (items: ProfileLine[] = []) =>
  items.map((i) => [i.en, i.fr ?? '', i.rw ?? ''].join(' / ').replace(/( \/ )+$/, '')).join('\n');

export const toForm = (p: ProfileBody): ProfileForm => ({
  truth_label: p.truth_label,
  source_note: p.source_note ?? '',
  release_year: p.release_year ? String(p.release_year) : '',
  support_until: p.support_until ?? '',
  specs: (p.specs ?? []).map((s) => `${s.label}: ${s.value}`).join('\n'),
  strengths: joinLines(p.strengths),
  limits: joinLines(p.limits),
  common_issues: joinLines(p.common_issues),
  care_tips: joinLines(p.care_tips),
});

export const toBody = (f: ProfileForm, status: ProfileBody['status']) => ({
  status,
  truth_label: f.truth_label,
  source_note: f.source_note.trim() || null,
  release_year: f.release_year ? Number(f.release_year) : null,
  support_until: f.support_until.trim() || null,
  specs: parseSpecs(f.specs),
  strengths: parseLines(f.strengths),
  limits: parseLines(f.limits),
  common_issues: parseLines(f.common_issues),
  care_tips: parseLines(f.care_tips),
});
