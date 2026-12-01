from typing import Annotated

from fastapi import Depends

from app import composition
from app.modules.attachments.application.delete import DeleteAttachment
from app.modules.attachments.application.download import DownloadAttachment, DownloadThumbnail
from app.modules.attachments.application.ports import (
    AttachmentRepository,
    AttachmentStorage,
    TransactionLookup,
)
from app.modules.attachments.application.queries import ListAttachments, SearchAttachments
from app.modules.attachments.application.thumbnail import UploadThumbnail
from app.modules.attachments.application.upload import UploadAttachment
from app.modules.attachments.infrastructure.repository import SqlAttachmentRepository
from app.modules.auth.api.deps import ClockDep, SessionDep, SettingsDep, get_uow
from app.modules.vision.application.ports import ImageAnalyzer, RequestCounter
from app.shared.uow import UnitOfWork

Uow = Annotated[UnitOfWork, Depends(get_uow)]


def get_attachment_repository(session: SessionDep) -> AttachmentRepository:
    return SqlAttachmentRepository(session)


def get_attachment_storage(settings: SettingsDep) -> AttachmentStorage:
    return composition.attachment_storage(settings)


def get_transaction_lookup(session: SessionDep) -> TransactionLookup:
    return composition.attachment_transaction_lookup(session)


def get_attachment_analyzer(settings: SettingsDep) -> ImageAnalyzer:
    return composition.image_analyzer(settings)


def get_attachment_counter() -> RequestCounter:
    return composition.vision_request_counter()


Repo = Annotated[AttachmentRepository, Depends(get_attachment_repository)]
Storage = Annotated[AttachmentStorage, Depends(get_attachment_storage)]
Lookup = Annotated[TransactionLookup, Depends(get_transaction_lookup)]


def get_upload_attachment(
    settings: SettingsDep,
    repo: Repo,
    storage: Storage,
    lookup: Lookup,
    analyzer: Annotated[ImageAnalyzer, Depends(get_attachment_analyzer)],
    counter: Annotated[RequestCounter, Depends(get_attachment_counter)],
    uow: Uow,
    clock: ClockDep,
) -> UploadAttachment:
    return UploadAttachment(
        repo,
        storage,
        lookup,
        analyzer,
        counter,
        uow,
        clock,
        max_bytes=settings.attachment_max_bytes,
        max_per_transaction=settings.attachment_max_per_transaction,
        index_requests_per_hour=settings.vision_requests_per_hour,
    )


def get_upload_thumbnail(
    settings: SettingsDep, repo: Repo, storage: Storage, uow: Uow
) -> UploadThumbnail:
    return UploadThumbnail(repo, storage, uow, settings.attachment_thumbnail_max_bytes)


def get_download_attachment(repo: Repo, storage: Storage) -> DownloadAttachment:
    return DownloadAttachment(repo, storage)


def get_download_thumbnail(repo: Repo, storage: Storage) -> DownloadThumbnail:
    return DownloadThumbnail(repo, storage)


def get_list_attachments(repo: Repo, lookup: Lookup) -> ListAttachments:
    return ListAttachments(repo, lookup)


def get_delete_attachment(
    repo: Repo, storage: Storage, uow: Uow, clock: ClockDep
) -> DeleteAttachment:
    return DeleteAttachment(repo, storage, uow, clock)


def get_search_attachments(repo: Repo) -> SearchAttachments:
    return SearchAttachments(repo)
