from typing import Any, Dict

from pydantic import BaseModel, model_validator


class BaseListModel(BaseModel):
    @model_validator(mode="before")
    @classmethod
    def convert(cls, data: list) -> Dict[str, Any]:
        var_names = cls.model_json_schema()["properties"].keys()
        return dict(zip(var_names, data))


class NamedModel(BaseModel):
    @model_validator(mode="before")
    @classmethod
    def convert(cls, data: list) -> Dict[str, Any]:
        name = list(data.keys())[0]
        content = data[name]
        content.update({"name": name})
        return content
