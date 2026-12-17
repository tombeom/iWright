"""Read only the fields used by the Settings accessibility snapshots.

No registration in bpylist2's process-wide class map. Skip raw element bytes,
style runs, decorations and unsupported objects instead of constructing them.
"""
import plistlib
from bpylist2 import archiver


class _Fields:
    @staticmethod
    def decode_archive(obj):
        return {k: obj.decode(k) for k in (
            'pid', 'objectID', 'associatedTranslationObject', 'associatedRequestType',
            'attribute', 'resultData', 'NS.rectval', 'NSString',
        ) if k in obj.object}


class _Scalar:
    @staticmethod
    def decode_archive(obj):
        if 'NS.data' in obj.object:
            return obj.decode('NS.data')
        if 'NS.string' in obj.object:
            return obj.decode('NS.string')
        return obj.decode('NS.bytes').decode('utf-8', errors='replace')


class _Map:
    @staticmethod
    def decode_archive(obj):
        result = {}
        for k, v in zip(obj.decode('NS.keys'), obj.decode('NS.objects'), strict=True):
            key = obj.decode_index(k)
            if isinstance(key, (int, str)):
                result[key] = obj.decode_index(v)
        return result


class _Reader(archiver.Unarchive):
    def class_for_uid(self, index):
        kind = self.objects[index.data]['$classname'].replace('NSMutable', 'NS')
        return {'NSArray': archiver.ListArchive, 'NSDictionary': _Map,
                'NSString': _Scalar, 'NSData': _Scalar}.get(kind, _Fields)

    def decode_object(self, index):
        if not isinstance(index, plistlib.UID):
            return index
        obj = self.objects[index.data]
        if isinstance(obj, dict) and '$class' not in obj:
            return obj
        return super().decode_object(index)


def unpack(blob):
    """Unwrap one keyed archive. Accept compact test envelopes too."""
    if len(blob) > 32 * 1024 * 1024:
        raise ValueError('AX response too large')
    plist = plistlib.loads(blob)
    if not isinstance(plist, dict) or plist.get('$archiver', 'NSKeyedArchiver') != 'NSKeyedArchiver':
        raise ValueError('Invalid AX archive')
    reader = _Reader(blob)
    reader.objects = plist['$objects']
    if len(reader.objects) > 250000:
        raise ValueError('Too many archived objects')
    return reader.decode_object(plist['$top']['root'])
