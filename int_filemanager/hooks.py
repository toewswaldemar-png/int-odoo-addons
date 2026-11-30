import os

from .models.int_filemanager_document import BLOB_FOLDER
from .tools.files import remove_path
from .tools.filestore import filestore


def uninstall_hook(env):
    """Remove the files of the documents from the filestore of the database.

    The documents go with the module, and the garbage collector of the files is a method of
    the module: what lies in ``<filestore>/int_filemanager`` would stay for ever, with nobody
    to look after it. It runs after the commit: if the uninstallation fails and is rolled
    back, the documents are still there and need their files.
    """
    path = os.path.join(filestore(env), BLOB_FOLDER)
    env.cr.postcommit.add(lambda: remove_path(path))
