from setuptools import find_namespace_packages, setup


setup(
    name="cli-anything-realestateagent-ai",
    version="0.1.0",
    description="Agent-native CLI harness for the RealEstateAgent AI app",
    packages=find_namespace_packages(include=["cli_anything.*"]),
    include_package_data=True,
    install_requires=[
        "click>=8.1.7",
        "prompt_toolkit>=3.0.43",
        "requests>=2.31.0",
    ],
    entry_points={
        "console_scripts": [
            "cli-anything-realestateagent-ai=cli_anything.realestateagent_ai.realestateagent_ai_cli:cli",
        ]
    },
)
