// BibTeX shown in a page's "How to cite" box (CiteBox.astro), and which pages show one. Keys of CITE are page slugs:
// results (/benchmark/results/<slug>/), devices (/devices/<slug>/) and examples (/benchmark/examples/<slug>/).
// The dataset entry comes first: its authors asked to be cited for the recordings (Monado, 2026-12-18). Every page that
// uses a third-party dataset shows the box; it starts open only for datasets we host on the Hub (HOSTED), closed for
// the rest (user, 2026-12-19). Dataset entries from Crossref (doi.org).
export const BIB: Record<string, { what: string; text: string }> = {
  msd: {
    what: 'The recordings: Monado SLAM Datasets',
    text: `@inproceedings{deMayoCremersPireMSD,
  title     = {The Monado SLAM Dataset for Egocentric Visual-Inertial Tracking},
  author    = {{de Mayo}, Mateo and Cremers, Daniel and Pire, Taih{\\'u}},
  booktitle = {2025 IEEE/RSJ International Conference on Intelligent Robots and Systems (IROS)},
  year      = {2025},
  pages     = {13111--13118},
  doi       = {10.1109/IROS60139.2025.11247240}
}`,
  },
  tumvi: {
    what: 'The recordings: TUM VI benchmark',
    text: `@inproceedings{schubert2018tumvi,
  title     = {The {TUM VI} Benchmark for Evaluating Visual-Inertial Odometry},
  author    = {Schubert, David and Goll, Thore and Demmel, Nikolaus and Usenko, Vladyslav and St{\"u}ckler, J{\"o}rg and Cremers, Daniel},
  booktitle = {2018 IEEE/RSJ International Conference on Intelligent Robots and Systems (IROS)},
  year      = {2018},
  pages     = {1680--1687},
  doi       = {10.1109/IROS.2018.8593419}
}`,
  },
  uzhfpv: {
    what: 'The recordings: UZH-FPV Drone Racing Dataset',
    text: `@inproceedings{delmerico2019uzhfpv,
  title     = {Are We Ready for Autonomous Drone Racing? The {UZH-FPV} Drone Racing Dataset},
  author    = {Delmerico, Jeffrey and Cieslewski, Titus and Rebecq, Henri and Faessler, Matthias and Scaramuzza, Davide},
  booktitle = {2019 International Conference on Robotics and Automation (ICRA)},
  year      = {2019},
  pages     = {6713--6719},
  doi       = {10.1109/ICRA.2019.8793887}
}`,
  },
  openmvis: {
    what: 'The calibration results and configs: OpenMVIS',
    text: `@misc{openmvis,
  title  = {{OpenMVIS}: open-source multi-visual-inertial sensor calibration},
  author = {{OpenMVIS Contributors}},
  year   = {2026},
  doi    = {10.5281/zenodo.24239182},
  url    = {https://openmvis.com}
}`,
  },
};

// Datasets with converted bags on Calibench-VI (converted/ on the Hub)
export const HOSTED = new Set(['msd']);

const MONADO = ['msd', 'openmvis'];
export const CITE: Record<string, string[]> = {
  'monado-mic': MONADO, 'monado-mgc': MONADO, 'monado-moc': MONADO,
  'valve-index': MONADO, 'hp-reverb-g2': MONADO, 'samsung-odyssey-plus': MONADO,
  monado: MONADO,
  'tum-vi': ['tumvi', 'openmvis'],     // results and example pages share the slug
  'uzh-fpv': ['uzhfpv', 'openmvis'],
};
