# 库存超时后，ERPNext 能查回什么

**已知预留单号时，可以按号核对这张单是否已取消。** 如果请求超时，只有「可用库存又是 20」和空的在用预留列表，就仍然要停下来查原请求。预留过再取消、从来没提交预留，都能出现这个画面。[RPF-610](https://github.com/MyKr-YSteinsK/runproof/issues/499) · [本地库存对照](STAGE_CLOSEOUT.md#rpf-610-可用库存相同的两种原因)

## 原生证据能回答的问题

复核范围为 ERPNext 16.64.1 与 Frappe 16.68.0 的公开源码，业务限定为销售订单上按数量预留的商品。本机对照用合成材料，实际站点上的角色、字段可见性和回读结果待验。[ERPNext 版本](https://github.com/frappe/erpnext/releases/tag/v16.64.1) · [Frappe 版本](https://github.com/frappe/frappe/releases/tag/v16.68.0)

| 手头有什么 | 维护者能得出什么结论 |
| --- | --- |
| 已从可信来源登记原请求对应的预留单号，按号取得同一张单的 `docstatus=2` 和 `status=Cancelled` | 这张预留单已取消。库存是否全部释放、是否因到期触发，分别需要数量流水和释放原因。 |
| 订单行的在用预留列表为空，当前库存恰好恢复原值 | 只知道查询时列表里没有在用单。原请求保持待查。 |
| 按订单行查到一个候选单，原请求与单号的对应关系缺失 | 只能列为候选。同一订单行可以再次预留。 |
| 按号查询被拒绝、返回 404、字段不可读或关键字段对不上 | 原请求保持待查。先核对来源、读权限和登记的单号。 |

ERPNext 的取消流程沿用同一张 `Stock Reservation Entry`，更新预留量、状态和库存仓位。订单的在用预留查询始终要求单据处于已提交状态，所以取消后会从该列表消失。对已知单号，可以走普通的文档读取 `GET /api/v2/document/Stock%20Reservation%20Entry/<单号>/`。该接口检查整张单和字段各自的读取权限。[取消流程](https://github.com/frappe/erpnext/blob/3eb2a9435466b6b12667f37d0ef8318ba4f0ca35/erpnext/stock/doctype/stock_reservation_entry/stock_reservation_entry.py#L146-L151) · [状态计算](https://github.com/frappe/erpnext/blob/3eb2a9435466b6b12667f37d0ef8318ba4f0ca35/erpnext/stock/doctype/stock_reservation_entry/stock_reservation_entry.py#L2362-L2383) · [在用预留筛选](https://github.com/frappe/erpnext/blob/3eb2a9435466b6b12667f37d0ef8318ba4f0ca35/erpnext/stock/doctype/stock_reservation_entry/stock_reservation_entry.py#L2298-L2334) · [Frappe 文档读取](https://github.com/frappe/frappe/blob/1e59ebb8121933131de8bea83d58e8e6c80ac43b/frappe/api/v2.py#L67-L78)

预留单号由系统生成。原生单据有订单、订单行、商品、公司、仓库、单位和数量字段。要解释原请求的结果，仍需从可信来源取得「原请求对应哪个单号」的回执。要确认回滚，还需拿到属于同一请求的事务终态。Frappe 在请求处理异常时可回滚事务，客户端超时只说明当时没收到结果。[预留单字段](https://github.com/frappe/erpnext/blob/3eb2a9435466b6b12667f37d0ef8318ba4f0ca35/erpnext/stock/doctype/stock_reservation_entry/stock_reservation_entry.json) · [请求异常处理](https://github.com/frappe/frappe/blob/1e59ebb8121933131de8bea83d58e8e6c80ac43b/frappe/app.py#L151-L163)

## 本机对照

逐一核对从两份固定提交取得的 7 个源码文件。10 组模拟读回覆盖已知单号的提交和取消、同订单行的单一候选、读权限、缺字段、错仓、错单号、部分交付和状态冲突。给「曾预留并取消」与「未提交预留」相同的期末库存，模拟的在用查询返回完全相同的字节。ERPNext 实例的响应还需要另做实测。

在原有 RunProof 核验器上复跑四组目录。缺证据的两组用新目录和新索引，保留原样例。

| 有哪些回执 | 核验器输出 | 退出码 |
| --- | --- | --- |
| 原请求的预留与同单号到期释放 | `RESERVED_THEN_EXPIRED` | 0 |
| 原请求的事务回滚 | `NO_COMMITTED_RESERVATION` | 0 |
| 原请求的预留回执，缺到期释放 | `NEEDS_REVIEW / EXPIRY_UNCONFIRMED` | 2 |
| 只有原请求和期末库存，流水为空 | `NEEDS_REVIEW / ORIGINAL_OUTCOME_MISSING` | 2 |

四组的进一步写入授权均为关闭。[普通 Python 复跑两组完整样例](../项目源文件/RUNBOOK.md#复跑库存预留对照) · [本机原始记录索引](../项目源文件/HANDOFF_INDEX.md#库存预留的两种终态解释)

## 接入前要验证的证据

1. 从业务端取得原请求对应的预留单号，或同一请求的权威回滚回执。回执应在客户端没收到写入响应时依然可查。
2. 先从明确的站点和只读角色核查单号、公司、订单行、商品、仓库、单位和数量。需要复现已提交、已取消以及角色看不全字段三种情况。
3. 要判为到期释放，还须读到同一预留单号下的释放数量、原因和时间。只有取消状态时，将结论限于单据层。如果曾交付、消耗或转移，已释放数量按流水另查。

[隔离样例](STAGE_CLOSEOUT.md#rpf-611-库存请求超时后的只读取证)已证明，业务库留有原请求回执和同号释放流水时，客户端失去响应后仍可只读采集和独立复核。ERPNext 保留为已知单号的取消核对候选，其真实站点仍需验证上述材料。初筛中 Saleor 的默认到期字段在无在用预留时返回空值，Medusa 的示例会在发货或管理操作后移除预留。这两条读入路径也需要额外的原请求历史来源。[Saleor 预留](https://docs.saleor.io/developer/stock/stock-reservation#testing-checkout-for-reservations) · [Medusa 预留](https://docs.medusajs.com/user-guide/inventory/reservations)

[另外两种库存系统的接入复核](STOCK_SITE_ACCEPTANCE.md)记录了按购物车键读回和已抵消流水被清理的对照。
