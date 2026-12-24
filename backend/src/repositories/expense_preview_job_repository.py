from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import and_, delete, func, insert, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from core.entities import ExpensePreviewJobError, ExpensePreviewJobStatus
from core.exceptions import ConflictError, NotFoundError
from core.schemas import (
    ExpensePreviewJobFile,
    ExpensePreviewJobInput,
    ExpensePreviewJobResult,
    LockedWalletSettings,
    PhotoExtraction,
)
from core.schemas.api import ExpensePreviewJobState, ExpensePreviewOut
from models import currencies, files, wallets, workspace_wallets, workspaces
from models import expense_preview_job_files as job_files
from models import expense_preview_job_inputs as inputs
from models import expense_preview_jobs as jobs
from models import expense_preview_outbox as outbox


class ExpensePreviewJobRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def enqueue(
        self,
        *,
        job_id: UUID,
        workspace_id: UUID,
        user_id: UUID,
        key: UUID,
        fingerprint: str,
        data: ExpensePreviewJobInput,
        now: datetime,
    ) -> UUID:
        statement = (
            pg_insert(jobs)
            .values(
                id=job_id,
                workspace_id=workspace_id,
                user_id=user_id,
                idempotency_key=key,
                fingerprint=fingerprint,
                status=ExpensePreviewJobStatus.QUEUED,
                created_at=now,
                wallet_id=data.request.wallet_id,
                wallet_amount=data.request.wallet_amount,
                comment=data.request.comment,
            )
            .on_conflict_do_nothing(index_elements=[jobs.c.workspace_id, jobs.c.idempotency_key])
            .returning(jobs.c.id)
        )
        if await self._session.scalar(statement) is None:
            existing = await self.find_existing(workspace_id, user_id, key, fingerprint)
            if existing is None:
                raise NotFoundError("Задание распознавания не найдено")
            return existing
        await self._session.execute(
            insert(inputs).values(
                job_id=job_id,
                snapshot=data.model_dump(mode="json", exclude={"files"}),
            )
        )
        if data.files:
            await self._session.execute(
                insert(job_files),
                [
                    {"job_id": job_id, "file_id": file_ref.file_id, "position": index}
                    for index, file_ref in enumerate(data.files)
                ],
            )
        await self._session.execute(insert(outbox).values(job_id=job_id, next_attempt_at=now))
        return job_id

    async def find_existing(self, workspace_id: UUID, user_id: UUID, key: UUID, fingerprint: str) -> UUID | None:
        row = (
            await self._session.execute(
                select(jobs.c.id, jobs.c.fingerprint)
                .select_from(jobs.join(workspaces, jobs.c.workspace_id == workspaces.c.id))
                .where(
                    jobs.c.workspace_id == workspace_id,
                    jobs.c.user_id == user_id,
                    jobs.c.idempotency_key == key,
                    workspaces.c.user_id == user_id,
                )
            )
        ).one_or_none()
        if row is None:
            return None
        if row.fingerprint != fingerprint:
            raise ConflictError("Ключ уже использован для другого задания распознавания")
        return UUID(str(row.id))

    @staticmethod
    def _owned(workspace_id: UUID, user_id: UUID):
        return (
            jobs.c.workspace_id == workspace_id,
            jobs.c.user_id == user_id,
            workspaces.c.user_id == user_id,
        )

    @staticmethod
    def _state_query():
        return select(
            jobs.c.id.label("job_id"),
            jobs.c.status,
            jobs.c.error_code,
            jobs.c.created_at,
            jobs.c.wallet_id,
            jobs.c.wallet_amount,
            jobs.c.comment,
            jobs.c.refine_error_code,
        ).select_from(jobs.join(workspaces, jobs.c.workspace_id == workspaces.c.id))

    async def list_jobs(
        self, workspace_id: UUID, user_id: UUID, limit: int, offset: int
    ) -> tuple[list[ExpensePreviewJobState], int]:
        conditions = (*self._owned(workspace_id, user_id), jobs.c.confirmed_at.is_(None))
        total = await self._session.scalar(
            select(func.count())
            .select_from(jobs.join(workspaces, jobs.c.workspace_id == workspaces.c.id))
            .where(*conditions)
        )
        rows = await self._session.execute(
            self._state_query()
            .where(*conditions)
            .order_by(jobs.c.created_at.desc(), jobs.c.id.desc())
            .limit(limit)
            .offset(offset)
        )
        return [ExpensePreviewJobState.model_validate(row) for row in rows.mappings()], int(total or 0)

    async def read_state(self, workspace_id: UUID, user_id: UUID, job_id: UUID) -> ExpensePreviewJobState:
        row = (
            (
                await self._session.execute(
                    self._state_query().where(*self._owned(workspace_id, user_id), jobs.c.id == job_id)
                )
            )
            .mappings()
            .one_or_none()
        )
        if row is None:
            raise NotFoundError("Задание распознавания не найдено")
        return ExpensePreviewJobState.model_validate(row)

    async def read_result(self, workspace_id: UUID, user_id: UUID, job_id: UUID) -> ExpensePreviewOut:
        row = await self._read_confirmation(workspace_id, user_id, job_id, lock=False)
        if row[0] is None:
            raise ConflictError("Результат распознавания недоступен")
        return row[0]

    async def lock_confirmation(
        self, workspace_id: UUID, user_id: UUID, job_id: UUID
    ) -> tuple[ExpensePreviewJobResult | None, UUID | None, str | None, list[UUID] | None]:
        return await self._read_confirmation(workspace_id, user_id, job_id, lock=True)

    async def _read_confirmation(
        self, workspace_id: UUID, user_id: UUID, job_id: UUID, *, lock: bool
    ) -> tuple[ExpensePreviewJobResult | None, UUID | None, str | None, list[UUID] | None]:
        statement = (
            select(
                jobs.c.status,
                jobs.c.result,
                jobs.c.wallet_id,
                jobs.c.confirmation_key,
                jobs.c.confirmation_fingerprint,
                jobs.c.confirmed_expense_ids,
            )
            .select_from(jobs.join(workspaces, jobs.c.workspace_id == workspaces.c.id))
            .where(*self._owned(workspace_id, user_id), jobs.c.id == job_id)
        )
        if lock:
            statement = statement.with_for_update(of=jobs)
        row = (await self._session.execute(statement)).one_or_none()
        if row is None:
            raise NotFoundError("Задание распознавания не найдено")
        result = (
            ExpensePreviewJobResult.model_validate(row.result)
            if row.status == ExpensePreviewJobStatus.SUCCEEDED and row.wallet_id is not None and row.result is not None
            else None
        )
        return result, row.confirmation_key, row.confirmation_fingerprint, row.confirmed_expense_ids

    async def lock_wallet_settings(
        self, workspace_id: UUID, wallet_id: UUID, *, lock_workspace: bool
    ) -> LockedWalletSettings | None:
        if lock_workspace:
            # Создание связанных пополнений получает ту же блокировку до работы с кошельком.
            await self._session.execute(
                select(workspaces.c.id).where(workspaces.c.id == workspace_id).with_for_update(key_share=True)
            )
        base_currency = currencies.alias()
        statement = (
            select(currencies.c.code, base_currency.c.code, workspace_wallets.c.auto_topup_category_id)
            .select_from(
                workspace_wallets.join(wallets, workspace_wallets.c.wallet_id == wallets.c.id)
                .join(currencies, wallets.c.currency_id == currencies.c.id)
                .join(workspaces, workspace_wallets.c.workspace_id == workspaces.c.id)
                .join(base_currency, workspaces.c.currency_id == base_currency.c.id)
            )
            .where(
                workspace_wallets.c.wallet_id == wallet_id,
                workspace_wallets.c.workspace_id == workspace_id,
                wallets.c.user_id == workspaces.c.user_id,
            )
            .with_for_update(of=wallets, read=True)
        )
        row = (await self._session.execute(statement)).one_or_none()
        if row is None:
            return None
        currency, workspace_currency, auto_topup_category_id = row
        return LockedWalletSettings(
            currency=currency, workspace_currency=workspace_currency, auto_topup_category_id=auto_topup_category_id
        )

    async def list_file_ids(self, job_id: UUID) -> list[UUID]:
        statement = select(job_files.c.file_id).where(job_files.c.job_id == job_id).order_by(job_files.c.position)
        return list((await self._session.scalars(statement)).all())

    async def mark_confirmed(
        self, job_id: UUID, key: UUID, fingerprint: str, expense_ids: list[UUID], confirmed_at: datetime
    ) -> None:
        await self._session.execute(
            update(jobs)
            .where(jobs.c.id == job_id)
            .values(
                result=None,
                confirmed_at=confirmed_at,
                confirmation_key=key,
                confirmation_fingerprint=fingerprint,
                confirmed_expense_ids=expense_ids,
            )
        )
        await self._session.execute(delete(job_files).where(job_files.c.job_id == job_id))
        await self._session.execute(delete(inputs).where(inputs.c.job_id == job_id))

    async def remove(self, workspace_id: UUID, user_id: UUID, job_id: UUID) -> None:
        # Блокировка общая с подтверждением, чтобы оба действия не завершились успешно.
        row = (
            await self._session.execute(
                select(jobs.c.confirmed_at)
                .select_from(jobs.join(workspaces, jobs.c.workspace_id == workspaces.c.id))
                .where(*self._owned(workspace_id, user_id), jobs.c.id == job_id)
                .with_for_update(of=jobs)
            )
        ).one_or_none()
        if row is None:
            raise NotFoundError("Задание распознавания не найдено")
        if row.confirmed_at is not None:
            raise ConflictError("Задание уже подтверждено")
        await self._session.execute(delete(jobs).where(jobs.c.id == job_id))

    async def is_running(self, job_id: UUID) -> bool:
        return (
            await self._session.scalar(
                select(jobs.c.id).where(jobs.c.id == job_id, jobs.c.status == ExpensePreviewJobStatus.RUNNING)
            )
            is not None
        )

    async def start(self, job_id: UUID, now: datetime) -> ExpensePreviewJobInput | None:
        claimed = (
            await self._session.execute(
                update(jobs)
                .where(
                    jobs.c.id == job_id, jobs.c.status == ExpensePreviewJobStatus.QUEUED, jobs.c.wallet_id.is_not(None)
                )
                .values(status=ExpensePreviewJobStatus.RUNNING, started_at=now)
                .returning(jobs.c.refine_comment, jobs.c.result)
            )
        ).one_or_none()
        if claimed is None:
            return None
        refine_comment = claimed.refine_comment
        previous = (
            PhotoExtraction(receipts=ExpensePreviewJobResult.model_validate(claimed.result).receipts)
            if refine_comment is not None and claimed.result is not None
            else None
        )
        snapshot = await self._session.scalar(select(inputs.c.snapshot).where(inputs.c.job_id == job_id))
        file_rows = (
            await self._session.execute(
                select(job_files.c.file_id, files.c.storage_key, files.c.content_type)
                .select_from(job_files.join(files, job_files.c.file_id == files.c.id))
                .where(job_files.c.job_id == job_id)
                .order_by(job_files.c.position)
            )
        ).all()
        job_file_refs = tuple(
            ExpensePreviewJobFile(
                file_id=row.file_id,
                storage_key=row.storage_key,
                content_type=row.content_type,
            )
            for row in file_rows
        )
        if snapshot is None or not job_file_refs:
            await self.finish(job_id, result=None, error=ExpensePreviewJobError.INTERRUPTED)
            return None
        return ExpensePreviewJobInput.model_validate(
            {**dict(snapshot), "files": job_file_refs, "previous": previous, "refine_comment": refine_comment}
        )

    async def begin_refine(self, workspace_id: UUID, user_id: UUID, job_id: UUID, comment: str, now: datetime) -> None:
        row = (
            await self._session.execute(
                select(jobs.c.status, jobs.c.result, jobs.c.confirmed_at)
                .select_from(jobs.join(workspaces, jobs.c.workspace_id == workspaces.c.id))
                .where(*self._owned(workspace_id, user_id), jobs.c.id == job_id)
                .with_for_update(of=jobs)
            )
        ).one_or_none()
        if row is None:
            raise NotFoundError("Задание распознавания не найдено")
        has_input = await self._session.scalar(select(inputs.c.job_id).where(inputs.c.job_id == job_id)) is not None
        receipts = row.result.get("receipts") if row.result is not None else None
        refinable = row.status == ExpensePreviewJobStatus.SUCCEEDED and bool(receipts) and has_input
        if row.confirmed_at is not None or not refinable:
            raise ConflictError("Результат нельзя доработать")
        await self._session.execute(
            update(jobs)
            .where(jobs.c.id == job_id)
            .values(
                status=ExpensePreviewJobStatus.QUEUED,
                started_at=None,
                refine_comment=comment,
                refine_requested_at=now,
                refine_error_code=None,
            )
        )
        await self._session.execute(insert(outbox).values(job_id=job_id, next_attempt_at=now))

    async def finish(
        self,
        job_id: UUID,
        *,
        result: ExpensePreviewOut | None,
        error: ExpensePreviewJobError | None,
    ) -> None:
        refining = await self._session.scalar(
            select(jobs.c.refine_comment).where(jobs.c.id == job_id, jobs.c.status == ExpensePreviewJobStatus.RUNNING)
        )
        if refining is not None:
            values: dict[str, Any] = {
                "status": ExpensePreviewJobStatus.SUCCEEDED,
                "refine_comment": None,
                "refine_error_code": error,
            }
            if result is not None:
                values["result"] = result.model_dump(mode="json")
        else:
            values = {
                "status": ExpensePreviewJobStatus.SUCCEEDED if result is not None else ExpensePreviewJobStatus.FAILED,
                "error_code": error,
                "result": result.model_dump(mode="json") if result is not None else None,
            }
        finished = await self._session.scalar(
            update(jobs)
            .where(jobs.c.id == job_id, jobs.c.status == ExpensePreviewJobStatus.RUNNING)
            .values(**values)
            .returning(jobs.c.id)
        )
        if finished is not None:
            await self._session.execute(delete(outbox).where(outbox.c.job_id == job_id))
            if result is None and refining is None:
                await self._session.execute(delete(inputs).where(inputs.c.job_id == job_id))
                await self._session.execute(delete(job_files).where(job_files.c.job_id == job_id))

    async def recover(self, stale_before: datetime, queued_before: datetime) -> None:
        refining = jobs.c.refine_comment.is_not(None)
        stale_refines = (
            update(jobs)
            .where(
                refining,
                or_(
                    and_(jobs.c.status == ExpensePreviewJobStatus.RUNNING, jobs.c.started_at <= stale_before),
                    and_(jobs.c.status == ExpensePreviewJobStatus.QUEUED, jobs.c.refine_requested_at <= queued_before),
                ),
            )
            .values(
                status=ExpensePreviewJobStatus.SUCCEEDED,
                refine_comment=None,
                refine_error_code=ExpensePreviewJobError.INTERRUPTED,
            )
            .returning(jobs.c.id)
        )
        refine_ids = (await self._session.scalars(stale_refines)).all()
        if refine_ids:
            await self._session.execute(delete(outbox).where(outbox.c.job_id.in_(refine_ids)))
        interrupted = (
            update(jobs)
            .where(
                ~refining,
                or_(
                    and_(
                        jobs.c.status.in_([ExpensePreviewJobStatus.QUEUED, ExpensePreviewJobStatus.RUNNING]),
                        ~select(job_files.c.job_id).where(job_files.c.job_id == jobs.c.id).exists(),
                    ),
                    and_(jobs.c.status == ExpensePreviewJobStatus.RUNNING, jobs.c.started_at <= stale_before),
                    and_(jobs.c.status == ExpensePreviewJobStatus.QUEUED, jobs.c.created_at <= queued_before),
                    and_(jobs.c.wallet_id.is_(None), jobs.c.status != ExpensePreviewJobStatus.FAILED),
                ),
            )
            .values(status=ExpensePreviewJobStatus.FAILED, error_code=ExpensePreviewJobError.INTERRUPTED, result=None)
            .returning(jobs.c.id)
        )
        ids = (await self._session.scalars(interrupted)).all()
        if ids:
            await self._session.execute(delete(outbox).where(outbox.c.job_id.in_(ids)))
            await self._session.execute(delete(inputs).where(inputs.c.job_id.in_(ids)))
            await self._session.execute(delete(job_files).where(job_files.c.job_id.in_(ids)))

    async def lease_publications(self, now: datetime, until: datetime, token: UUID, limit: int) -> list[UUID]:
        selected = (
            select(outbox.c.job_id)
            .join(jobs, outbox.c.job_id == jobs.c.id)
            .where(
                outbox.c.next_attempt_at <= now,
                jobs.c.status == ExpensePreviewJobStatus.QUEUED,
                jobs.c.wallet_id.is_not(None),
            )
            .order_by(outbox.c.next_attempt_at, outbox.c.job_id)
            .limit(limit)
            .with_for_update(of=outbox, skip_locked=True)
        )
        return list(
            await self._session.scalars(
                update(outbox)
                .where(outbox.c.job_id.in_(selected))
                .values(next_attempt_at=until, claim_token=token)
                .returning(outbox.c.job_id)
            )
        )

    async def reschedule(self, job_id: UUID, token: UUID, next_attempt_at: datetime) -> None:
        await self._session.execute(
            update(outbox)
            .where(outbox.c.job_id == job_id, outbox.c.claim_token == token)
            .values(next_attempt_at=next_attempt_at, claim_token=None)
        )
