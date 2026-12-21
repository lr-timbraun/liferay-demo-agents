### Fixed
- **Microservice callbacks no longer fail a few minutes after a deploy** (`liferay-microservices`): the routes LDM publishes for Liferay get `:8080` back about every two minutes, so a repaired file didn't stay repaired and object actions failed again. The Python and Spring Boot templates now drop `:8080` from an https domain themselves.
