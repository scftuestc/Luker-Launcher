'use strict';

// --require 也会传入 worker 和 fork 子进程。只有启动器直连的服务入口读取 stdin。
const { isMainThread } = require('node:worker_threads');
const { resolve } = require('node:path');

if (isMainThread && !process.send && resolve(process.argv[1] || '') === resolve('server.js')) {
    // 提前停止时 EOF 会保留到服务注册退出处理器。启动失败时无需等待输入。
    process.on('newListener', function onListener(name) {
        if (name !== 'SIGINT') return;
        process.off('newListener', onListener);

        const input = process.stdin;
        input.once('end', () => process.emit('SIGINT', 'SIGINT'));
        input.resume();
        input.unref?.();
    });
}
