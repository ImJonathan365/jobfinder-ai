// Public ATS board links verified against listed Costa Rica roles on 2026-12-29.
export const catalog = [
  { employer: '3Y Health', url: 'https://jobs.ashbyhq.com/3y-health' },
  { employer: 'ActiveCampaign', url: 'https://jobs.lever.co/activecampaign' },
  { employer: 'airSlate', url: 'https://jobs.lever.co/airslate' },
  { employer: 'Aleph', url: 'https://jobs.lever.co/aleph' },
  { employer: 'Backblaze', url: 'https://job-boards.greenhouse.io/backblaze' },
  { employer: 'Bluelight Consulting', url: 'https://jobs.lever.co/bluelightconsulting', location: 'San Jose, Costa Rica' },
  { employer: 'Capchase', url: 'https://jobs.ashbyhq.com/capchase' },
  { employer: 'Clara', url: 'https://job-boards.greenhouse.io/clara' },
  { employer: 'Cloudbeds', url: 'https://job-boards.greenhouse.io/cloudbeds' },
  { employer: 'Coforge', url: 'https://job-boards.greenhouse.io/encora10' },
  { employer: 'Datacor', url: 'https://job-boards.greenhouse.io/datacor' },
  { employer: 'EBANX', url: 'https://job-boards.greenhouse.io/ebanx' },
  { employer: 'Empirical', url: 'https://jobs.ashbyhq.com/empirical' },
  { employer: 'JBS Dev', url: 'https://jobs.ashbyhq.com/jbs-dev' },
  { employer: 'Komodo Health', url: 'https://job-boards.greenhouse.io/komodohealth' },
  { employer: 'Latin Top Jobs Group', url: 'https://jobs.lever.co/ltjgroup' },
  { employer: 'Livefront', url: 'https://job-boards.greenhouse.io/livefront' },
  { employer: 'Manifest OS', url: 'https://jobs.ashbyhq.com/manifest-os' },
  { employer: 'Meridial', url: 'https://job-boards.eu.greenhouse.io/agency' },
  { employer: 'Mimica', url: 'https://jobs.ashbyhq.com/mimica' },
  { employer: 'NTT DATA', url: 'https://job-boards.greenhouse.io/nttdatausa' },
  { employer: 'OfficeSpace Software', url: 'https://job-boards.greenhouse.io/officespacesoftware' },
  { employer: 'Owner.com', url: 'https://jobs.ashbyhq.com/owner' },
  { employer: 'Penumbra', url: 'https://jobs.lever.co/penumbrainc' },
  { employer: 'Pragmatike', url: 'https://jobs.ashbyhq.com/pragmatike' },
  { employer: 'ROLLER', url: 'https://job-boards.greenhouse.io/roller' },
  { employer: 'SimSpace', url: 'https://jobs.ashbyhq.com/simspace-corporation' },
  { employer: 'Sterlington, PLLC', url: 'https://job-boards.greenhouse.io/sterlingtonpllc' },
  { employer: 'Sumo Logic', url: 'https://job-boards.greenhouse.io/sumologic' },
  { employer: 'Tebra', url: 'https://job-boards.greenhouse.io/tebra' },
  { employer: 'Tweag by Modus Create', url: 'https://job-boards.greenhouse.io/tweag' },
  { employer: 'Veeam Software', url: 'https://job-boards.eu.greenhouse.io/veeamsoftware' },
  { employer: 'Worldly', url: 'https://jobs.ashbyhq.com/worldly' },
  { employer: 'Zscaler', url: 'https://job-boards.greenhouse.io/zscaler' },
].map(board => {
  const url = new URL(board.url)
  const kind = url.hostname === 'jobs.lever.co' ? 'lever' as const
    : url.hostname === 'jobs.ashbyhq.com' ? 'ashby' as const : 'greenhouse' as const
  return { ...board, kind, token: url.pathname.slice(1) }
})
