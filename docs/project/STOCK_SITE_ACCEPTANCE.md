# 库存候选站点的只读取证条件

**一张单现在显示已到期，和一笔到期释放流水，能回答不同的问题。** RunProof 要还原原请求的业务效果，需要能按原请求找到事务回执，再用同一预留单号核对释放数量、原因和时间。公开资料里，commercetools 有可尝试的按键读回路径。ERPNext 适合核对已知单号的取消状态。Adobe Commerce 的预留流水需要在清理前保全。[库存超时隔离对照](STAGE_CLOSEOUT.md#rpf-611-库存请求超时后的只读取证) · [ERPNext 源码复核](STOCK_READBACK_REVIEW.md) · [RPF-611](https://github.com/MyKr-YSteinsK/runproof/issues/500)

## commercetools 能查到哪一步

对新建单商品购物车的试验，可在发请求前登记购物车键和商品行键。响应丢失后，按键读购物车，展开目标商品行的 `reservation`，就有机会找回预留单号及其当前状态。一次创建沿用一个预先登记的键，已有购物车的同一键可以对应多次操作。范围、商品、库存条目和数量要与原请求逐项核对。[购物车按键读取](https://docs.commercetools.com/api/projects/carts#get-cart-in-store-by-key) · [预留与库存接口](https://docs.commercetools.com/api/inventory-apis-overview#reservations) · [商品行字段](https://docs.commercetools.com/api/projects/carts#lineitem)

下面是公开文档中的只读入口，路径里的标识需来自已经登记的站点和读回对象。

| 要核对什么 | 路径和公开权限 |
| --- | --- |
| 购物车、商品行和展开的预留 | `GET /{projectKey}/in-store/key={storeKey}/carts/key={cartKey}?expand=lineItems[*].reservation`。优先使用该店的 `view_orders:{projectKey}:{storeKey}`。[读取接口](https://docs.commercetools.com/api/projects/carts#get-cart-in-store-by-key) · [展开规则](https://docs.commercetools.com/api/general-concepts#reference-expansion) |
| 预先登记的库存条目及其 SKU、供货渠道、可用量 | `GET /{projectKey}/inventory/{inventoryId}`，使用 `view_products:{projectKey}`。当前可用量用来对照现状。[库存条目](https://docs.commercetools.com/api/projects/inventory#get-inventoryentry-by-id) |
| 项目的自动释放设置 | `GET /{projectKey}`，使用 `view_project_settings:{projectKey}`。读取时的设置只说明当时读到的配置。[项目读取](https://docs.commercetools.com/api/projects/project#get-project) · [自动释放设置](https://docs.commercetools.com/api/projects/project#set-release-expired-reservations) |

匹配的预留资源可以报告 `Expired` 或 `Released`，并给出资源里的数量。计划到期时间 `expiresAt` 与状态更新之间可能相隔数分钟，`lastModifiedAt` 记的是资源最后修改时间。要得出某笔实际释放的精确时间和数量，还要从可信来源获取对应流水。购物车允许部分商品预留成功。购物车删除会移除关联预留。查到购物车但缺目标行、查到未展开的引用或只得到 404，都应保留待查。[预留字段与状态](https://docs.commercetools.com/api/projects/reservations) · [部分成功](https://docs.commercetools.com/api/inventory-apis-overview#reserve-all-items-in-a-cart) · [购物车删除与释放](https://docs.commercetools.com/commerce/inventory-overview#reservations)

库存审计的 `SetReservationsChange` 可以列出增减的条目。官方定义将它描述为库存数量更新后的后台变化。它的条目只有 `owner`、`quantity`、`createdAt` 和 `checkoutStartedAt`。审计记录有库存资源和修改时间，条目里缺预留单号与释放原因。两笔属于同一购物车、数量与时间字段相同的预留，可能留下相同的审计条目。默认 Basic 审计覆盖 Merchant Center 来源的变更，实际 API 来源的覆盖和保留期需要按站点核对。[审计覆盖范围](https://docs.commercetools.com/change-history-api/overview#behavior-and-record-storage) · [库存审计事件](https://docs.commercetools.com/change-history-api/change-types/inventories#set-reservations) · [固定版本的审计条目定义](https://github.com/commercetools/commercetools-api-reference/blob/7758d002e66342dec67197c2d6f0605e76e083ea/api-specs/history/types/common/Reservation.raml)

## Adobe Commerce 的原始流水会被清理

固定版本的普通库存接口可按 SKU 和库存编号读当前可售数量。预留行在清理前保留带符号的数量以及订单和事件类型。下单占用和订单取消补偿分属不同流水行。模块按订单对象标识处理已抵消的组，并在例行任务中删除这些行。业务仍有历史，迟来读回时库存与空表却可能和从未预留相同。原始流水的保留时长必须覆盖超时调查和交接周期。[可售库存接口](https://github.com/magento/inventory/blob/94f468376466445f9b5b432a425daa886d387f77/InventorySalesApi/etc/webapi.xml#L10-L15) · [表字段](https://github.com/magento/inventory/blob/94f468376466445f9b5b432a425daa886d387f77/InventoryReservations/etc/db_schema.xml#L10-L18) · [源码清理条件](https://github.com/magento/inventory/blob/94f468376466445f9b5b432a425daa886d387f77/InventoryReservations/Model/ResourceModel/CleanupReservations.php#L44-L81) · [官方库存说明](https://experienceleague.adobe.com/en/docs/commerce-admin/inventory/basics/selection-reservations#removing-processed-reservations)

## 本机对照和实际试点条件

用 Python 3.11 和 3.12 各核对 26 份参考材料，其中 19 份是固定 Git 文件。各跑了 12 组仿照公开格式的购物车读回，以及三组 SQLite 流水留存对照。把两笔不同单号的合成预留按审计格式保存后，两个条目逐字节相同。SQLite 中一笔先占用三件、取消后归还三件的交易，模拟清理两行后，可售库存 20 件与空流水都和从未预留的一组相同。仍占用三件的一组保留原行，可售库存是 17 件。

在原 RunProof 核验器上复跑六组交接。完整的同号到期释放与明确回滚各退出 0。无终态、缺释放、仅有手工取消均退出 2。把缺少时间的条目硬当作到期事件时，核验器退出 3。所有结果的后续写入授权均关闭。测试使用合成材料和公开定义，真实租户的行为和读权限仍待实测。[原始记录索引](../项目源文件/HANDOFF_INDEX.md#从库存超时原请求找回回执)

1. 先验证隔离站点上，独立的只读角色能从预登记的请求查到同一购物车、商品行和预留单号。用错店、缺目标行和删掉购物车各做一组对照。
2. 要确认已经释放，保存同一预留编号的数量、原因与实际事件时间。检查材料的留存覆盖调查窗口。遇到只有当前状态或历史条目缺单号时，将报告限于观察到的状态或条目变动。
3. 要确认从未生效，取得绑定原请求的明确失败或回滚回执。原始响应丢失且没有可查证的终态时，继续待查。实际接入范围由站点能交付的证据决定。
