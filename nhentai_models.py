#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""nhentai API v2 响应模型（插件所需子集）。"""

from __future__ import (unicode_literals, division, absolute_import, print_function)

from dataclasses import dataclass, field
from typing import Any

__license__ = 'GPL v3'


@dataclass
class NhentaiTag:
    id: int
    type: str
    name: str
    slug: str = ''
    url: str = ''

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> 'NhentaiTag':
        return cls(
            id=data['id'],
            type=data['type'],
            name=data['name'],
            slug=data.get('slug', ''),
            url=data.get('url', ''),
        )


@dataclass
class GalleryTitle:
    english: str
    pretty: str
    japanese: str | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> 'GalleryTitle':
        return cls(
            english=data.get('english', ''),
            japanese=data.get('japanese'),
            pretty=data.get('pretty', ''),
        )


@dataclass
class CoverInfo:
    path: str
    width: int = 0
    height: int = 0

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> 'CoverInfo':
        return cls(
            path=data['path'],
            width=data.get('width', 0),
            height=data.get('height', 0),
        )


@dataclass
class GalleryListItem:
    id: int
    media_id: str
    english_title: str
    thumbnail: str = ''
    japanese_title: str | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> 'GalleryListItem':
        return cls(
            id=data['id'],
            media_id=data.get('media_id', ''),
            english_title=data.get('english_title', ''),
            japanese_title=data.get('japanese_title'),
            thumbnail=data.get('thumbnail', ''),
        )


@dataclass
class PaginatedGalleries:
    result: list[GalleryListItem]
    num_pages: int = 1

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> 'PaginatedGalleries':
        return cls(
            result=[GalleryListItem.from_dict(item) for item in data.get('result', [])],
            num_pages=data.get('num_pages', 1),
        )


@dataclass
class GalleryDetail:
    id: int
    media_id: str
    title: GalleryTitle
    cover: CoverInfo
    tags: list[NhentaiTag] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> 'GalleryDetail':
        return cls(
            id=data['id'],
            media_id=data.get('media_id', ''),
            title=GalleryTitle.from_dict(data.get('title', {})),
            cover=CoverInfo.from_dict(data.get('cover', {'path': ''})),
            tags=[NhentaiTag.from_dict(item) for item in data.get('tags', [])],
        )


@dataclass
class CdnConfig:
    image_servers: list[str]
    thumb_servers: list[str]

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> 'CdnConfig':
        return cls(
            image_servers=[str(item) for item in data.get('image_servers', [])],
            thumb_servers=[str(item) for item in data.get('thumb_servers', [])],
        )
