const fs = require('node:fs');
const line = fs.readFileSync('<HindsightRoot>/config/server.env','utf8').split(/\r?\n/).find(x=>x.startsWith('HINDSIGHT_API_TENANT_API_KEY='));
if (!line) throw new Error('Hindsight local API credential missing');
process.env.HINDSIGHT_API_TOKEN = line.slice(line.indexOf('=')+1).trim().replace(/^['"]|['"]$/g,'');
