from xah import Harness, classes


class Workshop(Harness):
    @classes
    def Instructions(cls):
        return []  # (1)!

    @classes
    def Providers(cls):
        return []  # (2)!

    @classes
    def Toolsets(cls):
        return []  # (3)!

    @classes
    def Commands(cls):
        return []  # (4)!
