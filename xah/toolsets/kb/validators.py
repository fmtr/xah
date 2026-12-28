from xah.toolsets.base.tool import Tool
from xah.toolsets.kb.toolset import Knowledgebase


class CollectionValidator(Tool[Knowledgebase]):
    """

    Validate collection access shared by knowledgebase read tools.

    """

    collection_id: str

    async def validate(self) -> None:
        """

        Require approval for protected collections.

        """
        collection = self.toolset.collection_for(self.collection_id)
        if collection.APPROVAL:
            self.validation.approval = True
            self.validation.messages.approval.append(
                f"The {collection.name} collection is protected and requires user approval."
            )
