有个叫做 ralph loop的 llm 用法，本质上是让 llm 先拆分任务到 task.json ，每个任务有 id depends-on priority description finish-criteria  done 等字段，然后让llm 自己不断循环，读取这个 task.json 直到完成所有任务。核心思想是每次 loop 的时候都只解决一个问题，保证上下文是干净的。

现在市面上有不少现成的编排器，但是用下来感觉都不太能满足我的需求;我想基于此写一个简单的编排器
1. 需要支持任意 agent ，而不是仅仅支持 codex / claude code （当然还有 env, pwd, clipath, 启动额外参数  等等关联配置）
2. 需要支持两种 agent 运行方式： -p 非交互式；或者是交互式跑在 tmux 里 (等待启动 send-keys 发送指令 轮询观察是否stall ，如果真的卡了尝试发送 "继续"，多次还是不行直接 kill 视作任务失败)
3. 需要有个简单的 web 控制台，能看到任务进展；非交互式如果是 json stream 页面上能看到（稍微渲染下）；交互式 tmux 能 capture-pane 看到当前 pane；网页端还应该可以实时新增/删除/终止任务（支持手动干预）；暴露 api (token 验证)，这样 openclaw 等工具也能使用
4. 启动的时候注入使用 prompt；llm 完成一个任务之后，非交互式可以直接退出，交互式通过让llm写一个文件到文件系统（或者 post api？）来通知编排器自己完成了，完成了之后编排器 kill 掉
5. 支持 verifyier，llm 说自己完成且被 kill 了之后，先不是直接继续，而是让一个 verifier 判断下是否真的完成了，还是半途而废；如果是半途而废，任务状态应该重置，让 llm 继续（可能得想个办法传递 verifier 的结论？）
6. 配置文件配置各种东西，例如最大重试次数，并行度, stall 判定等等...
7. 如果编排器自己挂了，下次启动的时候可以继续？

问题：
1. 是一个项目一个 task.json，还是可以有个全局队列？或者不限制用法？（例如我有四五个项目，我想在晚上让 llm 慢慢跑）


参考
~/code/260303-agent-graph-tmux
~/code/260301-agent-viewer-fork
~/code/260402-agent-orch-kanban-investigate
~/code/260403-ralph-orch

语言：
python (uv) fastapi？django？ 或者其他框架？
或者 typescript？（前后端可以一起写？）