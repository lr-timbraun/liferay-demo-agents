### Added
- **Microservices react to commerce orders** (`liferay-microservices`): object actions on Liferay's order object `L_COMMERCE_ORDER` can use its triggers `liferay/commerce_order_status` (an order was placed or changed its status) and `liferay/commerce_payment_status` (an order was paid). `--check` accepted only the standard triggers before. The microservice guide documents the payloads, the status codes and an example that confirms a payment on the order.

### Fixed
- **`standalone` object actions on system objects** (`liferay-microservices`): `--check` now refuses them, as Liferay does, instead of failing at deployment.
