# Controller–Service Layer Pattern

## Principle

- **Controllers**: Handle HTTP only — validate request (serializers), call service, return response. No business logic, no direct DB.
- **Services**: Hold all business logic — DB queries, filtering, calculations, orchestration. Input/output are plain data (dicts, primitives), not `request`/`Response`.
- **Serializers**: Used for **validation** of request body/query. Optionally for **response shaping** (serializer.data). No business logic inside serializers; keep `create()`/`update()` minimal or move that logic to the service.

---

## Controller responsibilities

1. **Validate input**  
   Use a request serializer (or query serializer) and `serializer.is_valid(raise_exception=True)`.

2. **Call service**  
   Pass `serializer.validated_data` (or parsed params) to a single service method.

3. **Return response**  
   Build `Response` from service result and appropriate status code. Use a response serializer only when it helps (e.g. list/detail).

4. **Handle top-level errors**  
   Catch service exceptions (e.g. `AppException`, `NotFound`) and map them to HTTP status and body. Controllers can also catch `ValidationError` from serializers and return 400.

---

## Service responsibilities

1. **All business logic**  
   Filtering, pagination, permissions checks, calculations, orchestration of multiple models.

2. **All DB access**  
   `Model.objects` queries, create/update/delete. No ORM code in controllers.

3. **Plain data in and out**  
   Accept dicts, UUIDs, ints, etc. Return dicts, model instances, or simple types. No `request` or `Response` in the service layer.

4. **Raise domain exceptions**  
   Use `AppException` (or similar) with codes so the controller can map them to HTTP (e.g. 404, 400, 403).

---

## Serializer usage

| Use case | Serializer role |
|----------|------------------|
| **Request body (POST/PUT/PATCH)** | Validate with a dedicated request serializer; pass `validated_data` to the service. |
| **Query params / list filters** | Validate with a serializer (e.g. `ListClientsRequestSerializer`) that takes `data=request.data` or `request.query_params`. |
| **Response** | Optional. Use a serializer with `instance=result` and `return Response(serializer.data)` for consistent JSON. |
| **Create/Update** | Prefer: validate with serializer, then service performs `create`/`update` from `validated_data`. Avoid heavy logic in `serializer.create()`/`update()`. |

---

## Example flow

```
Request → Controller (validate with serializer)
       → Service (business logic + DB)
       → Controller (build Response from service result)
       → Response
```

### Example: List clients

- **Controller**: Validate body with `ListClientsRequestSerializer` → call `ClientService.list_clients(org_id, **validated_data)` → return `Response(service_result, status=200)`.
- **Service**: Apply filters, pagination, annotate, return `{"data": [...], "total_records": n, "total_page": p, ...}`.
- **Serializer**: `ListClientsRequestSerializer` validates `filter`, `page_size`, `page_number`; no DB.

### Example: Create client

- **Controller**: Validate body with `ClientCreateSerializer` → call `ClientService.create_client(validated_data, context)` → return `Response(ClientListSerializer(client).data, status=201)`.
- **Service**: Resolve FKs (region, managed_by, organisation), `Client.objects.create(...)`, return client instance.
- **Serializer**: `ClientCreateSerializer` validates fields and uniqueness; `create()` can be a thin wrapper that calls the service or the logic can live entirely in the service.

---

## File layout

- **Controller**: `pulse_app/controller/<domain>_controller.py` — thin views.
- **Service**: `pulse_app/service/<domain>_service.py` — business logic.
- **Serializers**:  
  - Request: `*_request_serializer.py` or inline in existing serializer files (e.g. `ListClientsRequestSerializer`).  
  - Response: reuse existing list/detail serializers (e.g. `ClientListSerializer`, `ClientDetailSerializer`).

---

## Checklist for refactoring a controller

1. [ ] Introduce or reuse a **request serializer** for every endpoint (body/query).
2. [ ] Move all **DB and business logic** from the controller into a **service** method.
3. [ ] Controller only: **validate** → **service call** → **Response** (and exception handling).
4. [ ] Service methods take **plain arguments** and return **dicts or model instances**; no `request`/`Response`.
5. [ ] Use **response serializers** only where they simplify formatting (e.g. list/detail); otherwise build a dict in the service and return it.

---

## Modules updated (controller → service pattern)

- **Client** (full): `ClientService` + request serializers; controller thin.
- **User / profile**: `UserProfileService` (create_personal_profile, list_users, dept_desig, reporting_to, universities, degrees, create_education_profile) + `ListUsersRequestSerializer`, `SeedRequestSerializer`; `user_controller` thin. Auth/verify/set_password already use `user_service`; seeds use `UserSeedService`/`EmployeeSeedService`.
- **Region**: `region_service.list_regions()`; controller only serializes and returns.
- **Role**: `role_service.list_roles()`; controller only serializes and returns.
- **Tech weightage**: `tech_weightage_service` (list, create, update, delete); controller validates and calls service.
- **Tech lead**: `tech_lead_service.get_tech_leads(org_id)`; controller only serializes and returns.
- **DevOps dropdown**: `devops_service.get_devops_dropdown_users(org_id)`; controller only serializes and returns.
- **Dropdown**: Already uses `dropdown_service` for all dropdowns; no change.
- **Seed**: Already uses `SeedService` and `verify_secret_key`; no change.
- **Project / tech execution / devops execution**: Large modules; already use some services (e.g. `resource_allocation_service`, `consolidation_service`, `dropdown_service`). Can be refactored incrementally: move remaining logic into `project_service`, `tech_execution_service`, `devops_execution_service` and add request serializers so controllers only validate → call service → response.

---

## Improvements applied (client module)

- **`ClientService`** (`pulse_app/service/client_service.py`): All client business logic — create (with FK resolution), list (filter + pagination), get detail, update, soft-delete. No `request`/`Response`.
- **Request serializers** (`pulse_app/serializers/client_request_serializers.py`):  
  - `ListClientsRequestSerializer`: validates `filter`, `page_size`, `page_number`.  
  - `DeleteClientRequestSerializer`: validates `user_id`.  
  - `UpdateClientRequestSerializer`: validates update payload (name, contact_*, region, managed_by, etc.).
- **Client controller**: Only validates (with the above + `ClientCreateSerializer` for create), calls `ClientService`, and returns `Response`. No DB or business logic in the controller.
- **Create flow**: `ClientCreateSerializer` is used for validation only; `ClientService.create_client(validated_data, organisation_id)` performs the create and FK resolution (moved out of the serializer’s `create()` when using this flow).

---

## Audit: file naming, exceptions, response, service input

### File and folder naming

- **Controllers**: `pulse_app/controller/<domain>_controller.py`. Seed-related views: `pulse_app/controller/seed/` (`master_data.py`, `seed_tech_execution.py`, etc.).
- **Services**: `pulse_app/service/<domain>_service.py` (singular `service/`).
- **Serializers**: `*_serializer.py` or `*_request_serializers.py`; consistent spelling (e.g. `client_list_serializer.py`).
- **Models**: `pulse_app/model/`; import from `pulse_app.model`; Django `models.py` re-exports from `model/`.

### Exception handling (common AppException)

- **Single place**: `pulse_app/utils/exception_handler.py` defines `AppException(code, data=None)` and `custom_exception_handler`. Register it in DRF settings.
- **Services**: Raise `AppException(<code>)` for domain errors; use codes from `settings.ERROR_MESSAGES`.
- **Controllers**: Catch `AppException` and return consistent JSON (or let the global handler do it). Same shape: `success`, `code`, `message`, `data`.
- **Single module**: All exception and response handling is in `pulse_app/utils/exception_handler.py`; `error_handling.py` has been removed.

### Response layer

- **Success**: `success_response(code, data=None)` from `exception_handler` when a code exists in `settings.SUCCESS_MESSAGES`.
- **Validation**: `validation_error_response(serializer.errors)` from `exception_handler` (400).
- **Domain errors**: Handled by `custom_exception_handler` or catch `AppException` in controller with same structure.

### Service layer: only required request data

- **Do not pass `request` into services.** Services accept plain data: dicts (`validated_data`), UUIDs, IDs.
- **Controllers**: Validate with a request serializer, then call service with `serializer.validated_data`. Do not pass raw `request.data` with extra keys; use a serializer so only allowed fields are in `validated_data`.
- **Example**: `get_projects_hub` validates with `ListProjectsHubRequestSerializer`, then `get_projects_hub_service(serializer.validated_data, org_id)`. Service signature: `get_projects_hub_service(body, org_id)` with `body` containing only `page`, `page_size`, `filter`.

### Serializers: standard operations only

- **Request serializers**: Validation only; no DB, no business logic. Output is `validated_data` for the service.
- **Response serializers**: Map model/dict to JSON; no side effects.
- **Create/Update**: Prefer logic in the service. If `serializer.save()` is used, keep `create()`/`update()` minimal.
