import argparse

from .errors import SafeError


class JsonArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        raise SafeError('Invalid CLI arguments. Use --help for the required arguments and format.', 'input')
