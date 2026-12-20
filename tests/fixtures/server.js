// 两个项目共用的 ESM 入口。独立读取测试生成的单行配置，避免复用启动器算出的端口。
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createServer } from 'node:http';

const { name } = JSON.parse(readFileSync('package.json', 'utf8'));
const yamlPort = /^port: (\d+)/.exec(readFileSync('config.yaml', 'utf8'))[1];
const lukerPort = name === '@funnycups/luker' ? process.env.LUKER_PORT : undefined;
const port = Number(lukerPort ?? process.env.SILLYTAVERN_PORT ?? yamlPort);
assert.deepEqual(process.argv.slice(2), ['--browserLaunchEnabled', 'false']);

const server = createServer((req, res) => res.end('ok'));
process.on('SIGINT', () => server.close(() => console.log(`stopped ${name}`)));
server.listen(port, '127.0.0.1');
