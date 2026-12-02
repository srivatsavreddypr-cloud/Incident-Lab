import logging


def get_logger(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger(f"incidentlab.training.{path.parent.name}")
    logger.setLevel(logging.INFO)
    logger.propagate = False
    if not logger.handlers:
        handler = logging.FileHandler(path, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        logger.addHandler(handler)
    return logger
